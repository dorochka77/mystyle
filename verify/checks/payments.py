"""Оплата только через webhook: нет опроса, подделок и провайдера в GET-маршрутах.

Помимо запрещённых строк строится граф вызовов (по именам функций в backend/app и
main.py) от обработчика каждого маршрута и его зависимостей:
- GET-маршрут не доходит до платёжного провайдера (зависимость, фабрика, клиент);
- подтверждение оплаты и возврата достижимо только из ResultURL Robokassa,
  в том числе не из создания заказа и повтора оплаты.
"""

import ast
import inspect
import os
import sys
import textwrap
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from common import ROOT, finish, spec

SKIP_DIRS = {"node_modules", ".next", "__pycache__", ".venv"}


def forbidden_text(root: Path, s: dict[str, Any]) -> list[str]:
    problems: list[str] = []
    for entry, needles in s["forbidden_text"].items():
        p = root / entry
        if not p.exists():
            continue
        targets = [p] if p.is_file() else [f for f in p.rglob("*") if f.is_file()]
        for f in targets:
            if SKIP_DIRS & set(f.relative_to(root).parts) or f.suffix not in {".py", ".ts", ".tsx"}:
                continue
            text = f.read_text(encoding="utf-8")
            for n in needles:
                if n in text:
                    problems.append(f"{f.relative_to(root)} содержит запрещённое «{n}»")
    return problems


def _annotations(node: ast.AST) -> set[int]:
    """id узлов-аннотаций типов: упоминание типа в подписи — не обращение к нему."""
    skip: set[int] = set()
    for n in ast.walk(node):
        anns: list[ast.expr | None] = []
        if isinstance(n, ast.arg):
            anns.append(n.annotation)
        elif isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef):
            anns.append(n.returns)
        elif isinstance(n, ast.AnnAssign):
            anns.append(n.annotation)
        for a in anns:
            if a is not None:
                skip |= {id(x) for x in ast.walk(a)}
    return skip


def called(node: ast.AST) -> set[str]:
    """Имена, на которые ссылается код: вызовы, атрибуты, Depends(x), передача функций."""
    skip = _annotations(node)
    out: set[str] = set()
    for n in ast.walk(node):
        if id(n) in skip:
            continue
        if isinstance(n, ast.Name):
            out.add(n.id)
        elif isinstance(n, ast.Attribute):
            out.add(n.attr)
    return out


def call_graph(sources: Iterable[str]) -> dict[str, set[str]]:
    graph: dict[str, set[str]] = {}
    for text in sources:
        for n in ast.walk(ast.parse(text)):
            if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
                graph.setdefault(n.name, set()).update(called(n) - {n.name})
    return graph


def reaches(graph: dict[str, set[str]], start: set[str], targets: set[str]) -> set[str]:
    seen: set[str] = set()
    stack = list(start)
    while stack:
        name = stack.pop()
        if name in seen:
            continue
        seen.add(name)
        stack += [c for c in graph.get(name, ()) if c in graph or c in targets]
    return seen & targets


def route_rules(
    routes: list[tuple[str, str, set[str]]], graph: dict[str, set[str]], s: dict[str, Any]
) -> list[str]:
    """routes: (метод, путь, имена обработчика и его зависимостей)."""
    provider = set(s["provider_entry"])
    confirm = set(s["confirm_only_from_webhook"])
    problems: list[str] = []
    paths = {(m, p) for m, p, _ in routes}
    if ("POST", s["webhook_path"]) not in paths:
        problems.append(f"нет маршрута webhook {s['webhook_path']}")
    for route in s["create_routes"]:
        method, path = route.split(" ", 1)
        if (method, path) not in paths:
            problems.append(f"нет маршрута создания оплаты {route}")
    for method, path, names in routes:
        if "fake" in path.lower():
            problems.append(f"маршрут подделки в приложении: {path}")
        if method == "GET":
            hit = reaches(graph, names, provider)
            if hit:
                problems.append(f"GET {path} обращается к платёжному провайдеру: {', '.join(sorted(hit))}")
        if path != s["webhook_path"]:
            hit = reaches(graph, names, confirm)
            if hit:
                problems.append(f"{method} {path} подтверждает оплату в обход webhook: {', '.join(sorted(hit))}")
    return problems


def _names(dependant: Any) -> set[str]:
    out = {getattr(dependant.call, "__name__", "")}
    for sub in dependant.dependencies:
        out |= _names(sub)
    return out


def routes_of(app: Any) -> list[tuple[str, str, set[str]]]:
    from app.api.openapi import api_routes

    out: list[tuple[str, str, set[str]]] = []
    for r in api_routes(app):
        names = _names(r.dependant)
        # Обработчик, объявленный внутри фабрики (composition root), разбирается по исходнику.
        names |= _inline_names(r.endpoint)
        for m in r.methods:
            out.append((m, r.path, names))
    return out


def served_app(module: Any) -> Any:
    """Приложение, которое запускает production (`uvicorn main:app`), а не свежий create_app():
    маршрут, добавленный к main.app после сборки, тоже проверяется."""
    return module.app


def live_routes(root: Path) -> list[tuple[str, str, set[str]]]:
    sys.path.insert(0, str(root / "backend"))
    os.chdir(root / "backend")
    os.environ.setdefault("VG_ENVIRONMENT", "test")
    import main

    return routes_of(served_app(main))


def _inline_names(fn: Callable[..., Any]) -> set[str]:
    try:
        return called(ast.parse(textwrap.dedent(inspect.getsource(fn))))
    except (OSError, TypeError, SyntaxError):
        return set()


def sources(root: Path) -> list[str]:
    files = sorted((root / "backend" / "app").rglob("*.py")) + [root / "backend" / "main.py"]
    return [f.read_text(encoding="utf-8") for f in files if f.is_file()]


def check(root: Path, s: dict[str, Any]) -> list[str]:
    return forbidden_text(root, s) + route_rules(live_routes(root), call_graph(sources(root)), s)


if __name__ == "__main__":
    finish(check(ROOT, spec()["payments"]))
