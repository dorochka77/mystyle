"""Общие помощники проверок verify: корень репозитория и spec.yaml."""

import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]


def spec() -> dict[str, Any]:
    return yaml.safe_load((ROOT / "verify" / "spec.yaml").read_text(encoding="utf-8"))


def finish(problems: list[str]) -> None:
    for p in problems:
        print(f"  - {p}")
    sys.exit(1 if problems else 0)
