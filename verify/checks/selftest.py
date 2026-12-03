"""Самопроверка правил verify: для каждого правила чистый пример проходит,
а каждый грязный (включая пять обходов из аудита 2026-11-25) ловится.

Реестр ниже — единственный список правил verify; новое правило без пары
clean/dirty сюда не добавляется, и selftest падает, если run.sh запускает
проверку, которой нет в реестре.
"""

import ast
import tempfile
from collections.abc import Callable
from pathlib import Path

import frontend_imports
import imports
import legacy
import payments
import tree
from common import ROOT, finish, spec

S = spec()
Case = tuple[str, Callable[[], list[str]]]

# --- imports -----------------------------------------------------------------


def be(rel: str, layer: str, text: str) -> Callable[[], list[str]]:
    return lambda: imports.violations(rel, layer, text, S["imports"])


DOMAIN = "backend/app/domain/orders/entity.py"
IMPORTS_CLEAN: list[Case] = [
    ("абсолютный импорт своего слоя", be(DOMAIN, "domain", "from app.domain.errors import AppError\n")),
    ("относительный импорт внутри слоя", be(DOMAIN, "domain", "from ..errors import AppError\nfrom . import money\n")),
    ("urllib.parse в инфраструктуре", be("backend/app/infrastructure/x.py", "infrastructure", "from urllib.parse import quote\n")),
]
IMPORTS_DIRTY: list[Case] = [
    ("import_module под псевдонимом", be(DOMAIN, "domain", "from importlib import import_module as load\nm = load('x')\n")),
    ("from urllib import request в application", be("backend/app/application/x.py", "application", "from urllib import request\n")),
    ("домен импортирует инфраструктуру", be(DOMAIN, "domain", "from app.infrastructure.config import get_settings\n")),
    ("sqlalchemy в домене", be(DOMAIN, "domain", "import sqlalchemy\n")),
    # обход 1: относительный импорт чужого слоя
    ("относительный импорт чужого слоя", be(DOMAIN, "domain", "from ...infrastructure.config import get_settings\n")),
    # обход 2: динамический импорт
    ("динамический импорт", be(DOMAIN, "domain", "import importlib\nm = importlib.import_module('app.infrastructure.db')\n")),
    # обход 3: urllib.request в домене
    ("urllib.request в домене", be(DOMAIN, "domain", "import urllib.request\n")),
    ("сеть из application", be("backend/app/application/x.py", "application", "from urllib.request import urlopen\n")),
]

# --- frontend ----------------------------------------------------------------
SRC = ROOT / "frontend" / "src"


def fe(rel: str, text: str) -> Callable[[], list[str]]:
    return lambda: frontend_imports.violations(rel, text, S["imports"]["frontend"], SRC)


FRONT_CLEAN: list[Case] = [
    ("features импортирует shared", fe("features/a/x.ts", 'import { a } from "@/shared/lib/format";\n')),
    ("features ходит в API через контрактный клиент", fe("features/a/x.ts", 'import { api } from "@/shared/api/public-api";\n')),
    ("обратный импорт в комментарии", fe("shared/lib/x.ts", '// import { a } from "@/features/a";\nexport const x = 1;\n')),
]
FRONT_DIRTY: list[Case] = [
    ("URL со // перед импортом в той же строке", fe("shared/lib/x.ts", 'const u = "https://x.ru"; import { a } from "@/features/a/b";\n')),
    ("shared импортирует features", fe("shared/lib/x.ts", 'import { a } from "@/features/a/b";\n')),
    # обход 4: многострочный импорт
    ("многострочный обратный импорт", fe("shared/lib/x.ts", 'import {\n  a,\n  b,\n} from\n  "@/features/a/b";\n')),
    ("относительный обратный импорт", fe("shared/lib/x.ts", 'export { a } from "../../features/a/b";\n')),
    ("features зовёт API в обход контракта", fe("features/a/x.ts", 'import { requestJson } from "@/shared/api/http";\n')),
    ("shared/ui ходит в API", fe("shared/ui/X.tsx", 'const m = await import("@/shared/api/http");\n')),
]

# --- payments: граф вызовов от маршрутов ------------------------------------
PS = S["payments"]
APP_SRC = """
def get_payment_provider(): ...
def make_payment_provider(): ...
def confirm_from_provider(session, provider, pid): ...
def create_order(session, provider): _push(session, provider)
def _push(session, provider): provider.create()
def helper(): return make_payment_provider()
def order_view(order_id, repo): return repo.get(order_id)
def webhook(body, provider=Depends(get_payment_provider)): confirm_from_provider(None, provider, body)
"""
GRAPH = payments.call_graph([APP_SRC])
WEBHOOK = ("POST", PS["webhook_path"], {"webhook", "get_payment_provider"})
CREATE = [(r.split(" ", 1)[0], r.split(" ", 1)[1], {"create_order", "get_payment_provider"}) for r in PS["create_routes"]]


def pay(*extra: tuple[str, str, set[str]], graph_src: str = "") -> Callable[[], list[str]]:
    graph = payments.call_graph([APP_SRC, graph_src]) if graph_src else GRAPH
    return lambda: payments.route_rules([WEBHOOK, *CREATE, *extra], graph, PS)


def inline(src: str) -> set[str]:
    return payments.called(ast.parse(src))


PAY_CLEAN: list[Case] = [
    ("GET читает только БД", pay(("GET", "/api/orders/{order_id}", {"order_view"}))),
]
PAY_DIRTY: list[Case] = [
    ("GET с зависимостью провайдера", pay(("GET", "/api/x", {"order_view", "get_payment_provider"}))),
    ("GET через цепочку помощников", pay(("GET", "/api/x", {"order_view"}), graph_src="def order_view(i, r): return helper()\n")),
    # обход 5: GET, объявленный в сборке, напрямую создаёт провайдера
    ("GET из сборки с прямым вызовом провайдера", pay(("GET", "/api/leak", inline("def leak(i):\n    return make_payment_provider().get(i)\n")))),
    ("подтверждение оплаты из создания заказа", pay(graph_src="def _push(session, provider): confirm_from_provider(session, provider, '1')\n")),
    ("подтверждение оплаты из GET", pay(("GET", "/api/orders/{order_id}", {"order_view"}), graph_src="def order_view(i, r): confirm_from_provider(r, None, i)\n")),
    ("маршрут подделки", pay(("POST", "/api/pay/fake", set()))),
]


def text_rule(path: str, text: str) -> Callable[[], list[str]]:
    def run() -> list[str]:
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / path
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(text, encoding="utf-8")
            return payments.forbidden_text(Path(d), PS)

    return run


# Маршрут, добавленный к экспортированному main.app после create_app(), production обслуживает,
# поэтому verify обязан его видеть (аудит 2026-11-25, R03).
def _late_get(order_id: str) -> object:
    return make_payment_provider().get(order_id)  # noqa: F821 - разбирается только по исходнику


def served(late_route: bool) -> Callable[[], list[str]]:
    def run() -> list[str]:
        routes = payments.live_routes(ROOT)
        import main

        if late_route:
            main.app.add_api_route("/api/late/{order_id}", _late_get, methods=["GET"])
        try:
            found = payments.routes_of(payments.served_app(main)) if late_route else routes
            return payments.route_rules(found, payments.call_graph(payments.sources(ROOT)), PS)
        finally:
            if late_route:
                main.app.router.routes.pop()

    return run


PAY_CLEAN.append(("маршруты настоящего main.app", served(late_route=False)))
PAY_DIRTY.append(("GET к провайдеру, добавленный к main.app после сборки", served(late_route=True)))

PAY_CLEAN.append(("код без опроса оплаты", text_rule("backend/app/application/x.py", "def f(): return 1\n")))
PAY_DIRTY.append(("опрос оплаты в приложении", text_rule("backend/app/application/x.py", "def poll_payment(): ...\n")))

# --- tree и legacy на временном дереве --------------------------------------


def skeleton(d: Path) -> None:
    t = S["tree"]
    for name in t["root"]["required"]:
        (d / name).mkdir(parents=True, exist_ok=True) if "." not in name else (d / name).write_text("")
    for name in t["backend"]["required"]:
        p = d / "backend" / name
        p.parent.mkdir(parents=True, exist_ok=True)
        if "." in name:
            p.write_text("")
        else:
            p.mkdir(exist_ok=True)
    app = d / "backend" / "app"
    (app / "__init__.py").write_text("")
    for layer in t["app_layers"]:
        (app / layer).mkdir(exist_ok=True)
        (app / layer / "__init__.py").write_text("")
    for name in t.get("infra", {}).get("required", []):
        p = d / "infra" / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("")
    for name in t["frontend"]["required"]:
        p = d / "frontend" / name
        if "." in Path(name).name:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("{}")
        else:
            p.mkdir(parents=True, exist_ok=True)


def on_tree(mutate: Callable[[Path], None], rule: Callable[[Path], list[str]]) -> Callable[[], list[str]]:
    def run() -> list[str]:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            skeleton(root)
            mutate(root)
            return rule(root)

    return run


def tree_rule(root: Path) -> list[str]:
    return tree.check(root, S["tree"])


def legacy_rule(root: Path) -> list[str]:
    return legacy.check(root, S["legacy"])


def nothing(_: Path) -> None:
    pass


TREE_CLEAN: list[Case] = [("минимальное дерево", on_tree(nothing, tree_rule))]
TREE_DIRTY: list[Case] = [
    ("лишний слой в app", on_tree(lambda r: (r / "backend/app/utils").mkdir(), tree_rule)),
    ("лишнее в корне", on_tree(lambda r: (r / "scripts").mkdir(), tree_rule)),
    ("лишнее в frontend/src", on_tree(lambda r: (r / "frontend/src/lib").mkdir(), tree_rule)),
]
LEGACY_CLEAN: list[Case] = [("нет старых путей", on_tree(nothing, legacy_rule))]
LEGACY_DIRTY: list[Case] = [
    ("старый путь в коде", on_tree(lambda r: (r / "backend/main.py").write_text("P = 'apps/api'\n"), legacy_rule)),
    *[
        (f"{old} вернулся в корень", on_tree(lambda r, o=old: (r / o).write_text(""), legacy_rule))
        for old in S["legacy"].get("absent", [])
    ],
]

REGISTRY: dict[str, tuple[list[Case], list[Case]]] = {
    "tree": (TREE_CLEAN, TREE_DIRTY),
    "imports": (IMPORTS_CLEAN, IMPORTS_DIRTY),
    "frontend": (FRONT_CLEAN, FRONT_DIRTY),
    "legacy": (LEGACY_CLEAN, LEGACY_DIRTY),
    "payments": (PAY_CLEAN, PAY_DIRTY),
}
# openapi проверяется сравнением файла с приложением; его selftest — backend/tests/test_contract.py.
NOT_SELFTESTED = {"openapi", "selftest"}


def registered_in_runner() -> set[str]:
    names: set[str] = set()
    for line in (ROOT / "verify" / "run.sh").read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if len(parts) > 1 and parts[0] == "run":
            names.add(parts[1])
    return names


def main() -> list[str]:
    problems: list[str] = []
    missing = registered_in_runner() - set(REGISTRY) - NOT_SELFTESTED
    problems += [f"проверка {m} запускается без selftest" for m in sorted(missing)]
    for rule, (clean, dirty) in REGISTRY.items():
        if not clean or not dirty:
            problems.append(f"{rule}: нужна хотя бы одна пара clean/dirty")
        for name, case in clean:
            found = case()
            if found:
                problems.append(f"{rule}: чистый пример «{name}» отвергнут: {found[0]}")
        for name, case in dirty:
            if not case():
                problems.append(f"{rule}: нарушение «{name}» не поймано")
    return problems


if __name__ == "__main__":
    finish(main())
