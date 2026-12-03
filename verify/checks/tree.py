"""Дерево корня, backend/ и frontend/ соответствуют spec.yaml."""

from pathlib import Path
from typing import Any

from common import ROOT, finish, spec


def check(root: Path, s: dict[str, Any]) -> list[str]:
    problems: list[str] = []
    present = {p.name for p in root.iterdir()}
    for name in s["root"]["required"]:
        if name not in present:
            problems.append(f"в корне нет {name}")
    allowed = set(s["root"]["required"]) | set(s["root"]["allowed_hidden"])
    for name in sorted(present - allowed):
        if name.startswith(".") and name not in s["root"]["allowed_hidden"]:
            continue  # локальные служебные папки (.venv, .cache) не в git
        problems.append(f"лишнее в корне: {name}")

    for name in s["backend"]["required"]:
        if not (root / "backend" / name).exists():
            problems.append(f"нет backend/{name}")

    app = root / "backend" / "app"
    layers = set(s["app_layers"])
    if app.is_dir():
        for p in app.iterdir():
            if p.name in {"__init__.py", "__pycache__"}:
                continue
            if p.name not in layers:
                problems.append(f"в backend/app только слои, лишнее: {p.name}")
    for layer in sorted(layers):
        if not (app / layer / "__init__.py").is_file():
            problems.append(f"нет backend/app/{layer}/__init__.py")
    if not (app / "__init__.py").is_file():
        problems.append("нет backend/app/__init__.py")

    for entry in s.get("infra", {}).get("required", []):
        if not (root / "infra" / entry).exists():
            problems.append(f"нет infra/{entry}")

    front = root / "frontend"
    for name in s["frontend"]["required"]:
        if not (front / name).exists():
            problems.append(f"нет frontend/{name}")
    if (front / "src").is_dir():
        for p in (front / "src").iterdir():
            if p.name not in s["frontend"]["src_only"]:
                problems.append(f"в frontend/src только features и shared, лишнее: {p.name}")
    return problems


if __name__ == "__main__":
    finish(check(ROOT, spec()["tree"]))
