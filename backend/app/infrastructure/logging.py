"""JSON-логи в stdout. Персональные данные и секреты в логи не пишем."""

import json
import logging
import re
import sys
from datetime import UTC, datetime
from typing import Any

_TG_BOT_TOKEN_RE = re.compile(r"/bot[^/\s\"']+/", re.IGNORECASE)


def redact_secrets(text: str) -> str:
    """Скрывает токены Telegram Bot API (/bot<TOKEN>/) в тексте логов и исключений."""
    return _TG_BOT_TOKEN_RE.sub("/bot[REDACTED]/", text)


class SecretRedactionFilter(logging.Filter):
    """Фильтр логов: вырезает Telegram bot token из сообщений до форматирования."""

    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        redacted = redact_secrets(msg)
        if redacted != msg:
            record.msg = redacted
            record.args = None
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": redact_secrets(record.getMessage()),
        }
        if record.exc_info:
            payload["exc"] = redact_secrets(self.formatException(record.exc_info))
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(level: str) -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    handler.addFilter(SecretRedactionFilter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level)
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
