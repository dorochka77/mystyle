"""Старые пути (apps/api, apps/web, корневые compose и Dockerfile) не используются после переноса."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

from common import ROOT, finish, spec

SKIP_DIRS = {"node_modules", ".next", "__pycache__", ".venv", ".mypy_cache", ".ruff_cache"}


def files(root: Path, entry: str) -> Iterator[Path]:
    p = root / entry
    if p.is_file():
        yield p
    elif p.is_dir():
        for f in p.rglob("*"):
            if f.is_file() and not SKIP_DIRS & set(f.relative_to(root).parts):
                yield f


def check(root: Path, s: dict[str, Any]) -> list[str]:
    problems: list[str] = []
    for old in s.get("absent", []) + s["paths"]:
        if (root / old).exists():
            problems.append(f"{old} ещё существует")
    for entry in s["scan"]:
        for f in files(root, entry):
            if f.suffix in s["skip_suffixes"]:
                continue
            try:
                text = f.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            for old in s["paths"]:
                if old in text:
                    problems.append(f"{f.relative_to(root)} упоминает {old}")
    return problems


if __name__ == "__main__":
    finish(check(ROOT, spec()["legacy"]))
