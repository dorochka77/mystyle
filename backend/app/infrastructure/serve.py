"""Запуск HTTP API: число процессов берётся из VG_API_WORKERS или из числа ядер."""

from __future__ import annotations

import os
import sys

from app.infrastructure.process_size import api_workers


def main() -> None:
    os.execv(  # noqa: S606 — заменяем процесс на uvicorn
        sys.executable,
        [
            sys.executable,
            "-m",
            "uvicorn",
            "main:app",
            "--host",
            "0.0.0.0",  # noqa: S104 — как раньше: API слушает внутри сети Compose
            "--port",
            "8000",
            "--proxy-headers",
            "--forwarded-allow-ips",
            "*",
            "--workers",
            str(api_workers()),
        ],
    )


if __name__ == "__main__":
    main()
