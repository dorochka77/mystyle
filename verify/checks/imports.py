"""Направление импортов между слоями и запрещённые библиотеки в слоях бэкенда.

Учитываются абсолютные, относительные (from .. import) и динамические
(importlib.import_module / __import__) импорты; динамический импорт в app запрещён.
"""

import ast
from pathlib import Path
from typing import Any

from common import ROOT, finish, spec


def package_of(rel: str) -> list[str]:
    """backend/app/domain/x/y.py → ["app", "domain", "x"]; __init__.py — сам пакет."""
    parts = Path(rel).with_suffix("").parts
    parts = parts[parts.index("app") :]
    return list(parts[:-1])


def imported(tree: ast.AST, package: list[str]) -> list[tuple[int, str]]:
    out: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out += [(node.lineno, a.name) for a in node.names]
            if any(a.name == "importlib" or a.name.startswith("importlib.") for a in node.names):
                out.append((node.lineno, "<динамический импорт>"))
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0 and (node.module or "").split(".")[0] == "importlib":
                # from importlib import import_module as load — любое имя под псевдонимом
                out.append((node.lineno, "<динамический импорт>"))
            if node.level == 0:
                base = [node.module or ""]
            else:
                up = node.level - 1
                if up > len(package):
                    out.append((node.lineno, "<выше корня пакета>"))
                    continue
                base = package[: len(package) - up] + ([node.module] if node.module else [])
                if not node.module:
                    # from .. import x — каждый x может быть модулем
                    out += [(node.lineno, ".".join([*base, a.name])) for a in node.names]
                    continue
            out.append((node.lineno, ".".join(base)))
            # from urllib import request — тоже импорт модуля urllib.request
            out += [(node.lineno, ".".join([*base, a.name])) for a in node.names if a.name != "*"]
        elif isinstance(node, ast.Call):
            f = node.func
            name = f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else ""
            if name in {"import_module", "__import__"}:
                out.append((node.lineno, "<динамический импорт>"))
    return out


def violations(rel: str, layer: str, text: str, s: dict[str, Any]) -> list[str]:
    allowed = set(s["layers"][layer])
    forbidden = s["forbidden"].get(layer, [])
    problems: list[str] = []
    for line, mod in imported(ast.parse(text), package_of(rel)):
        if mod.startswith("<"):
            problems.append(f"{rel}:{line} {mod[1:-1]} в слое {layer}")
            continue
        parts = mod.split(".")
        if parts[0] == "app":
            target = parts[1] if len(parts) > 1 else ""
            if target != layer and target not in allowed:
                problems.append(f"{rel}:{line} слой {layer} импортирует app.{target}")
        elif parts[0] in {"main", "worker", "frontend"}:
            problems.append(f"{rel}:{line} app импортирует сборку или фронтенд: {mod}")
        else:
            for banned in forbidden:
                if mod == banned or mod.startswith(banned + "."):
                    problems.append(f"{rel}:{line} в слое {layer} запрещён {banned}")
    return problems


def check(root: Path, s: dict[str, Any]) -> list[str]:
    app = root / "backend" / "app"
    problems: list[str] = []
    for layer in s["layers"]:
        for f in sorted((app / layer).rglob("*.py")):
            rel = str(f.relative_to(root))
            problems += violations(rel, layer, f.read_text(encoding="utf-8"), s)
    return problems


if __name__ == "__main__":
    finish(check(ROOT, spec()["imports"]))
