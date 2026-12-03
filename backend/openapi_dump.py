"""Пишет backend/openapi.json из main.app — того приложения, что запускает production.

Запуск: uv run python openapi_dump.py  (или --check: только сравнить).
"""

import json
import sys
from pathlib import Path

from main import app

TARGET = Path(__file__).with_name("openapi.json")


def render() -> str:
    return json.dumps(app.openapi(), ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def main() -> int:
    text = render()
    if "--check" in sys.argv:
        if not TARGET.exists() or TARGET.read_text(encoding="utf-8") != text:
            print("backend/openapi.json устарел: uv run python openapi_dump.py", file=sys.stderr)
            return 1
        return 0
    TARGET.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
