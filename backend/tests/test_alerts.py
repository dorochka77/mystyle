"""Уведомления в Telegram: без настроек молчат, сбой Telegram не роняет вызов, повторы гасятся."""

from __future__ import annotations

import httpx
import pytest
from pydantic import SecretStr

from app.infrastructure import alerts


class _S:
    def __init__(self, token: str | None, chat: str | None) -> None:
        self.telegram_bot_token = SecretStr(token) if token else None
        self.telegram_chat_id = chat


@pytest.fixture(autouse=True)
def _reset() -> None:
    alerts._last_sent.clear()


def _patch(monkeypatch: pytest.MonkeyPatch, settings: _S, sent: list[dict[str, object]]) -> None:
    import app.infrastructure.config as config

    monkeypatch.setattr(config, "get_settings", lambda: settings)

    def fake_post(url: str, json: dict[str, object], timeout: float) -> httpx.Response:
        sent.append({"url": url, **json})
        return httpx.Response(200, request=httpx.Request("POST", url))

    monkeypatch.setattr(alerts.httpx, "post", fake_post)


def test_silent_without_token(monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[dict[str, object]] = []
    _patch(monkeypatch, _S(None, None), sent)
    alerts.alert("x", wait=True)
    assert sent == []


def test_sends_text_to_chat(monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[dict[str, object]] = []
    _patch(monkeypatch, _S("t0k", "42"), sent)
    alerts.alert("💰 Новый заказ", wait=True)
    assert len(sent) == 1
    assert sent[0]["chat_id"] == "42"
    assert sent[0]["text"] == "💰 Новый заказ"


def test_dedupe_suppresses_repeats(monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[dict[str, object]] = []
    _patch(monkeypatch, _S("t0k", "42"), sent)
    alerts.alert("a", dedupe="k", wait=True)
    alerts.alert("a", dedupe="k", wait=True)
    alerts.alert("b", dedupe="other", wait=True)
    assert [m["text"] for m in sent] == ["a", "b"]


def test_telegram_failure_does_not_raise_or_leak_token(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    import app.infrastructure.config as config

    monkeypatch.setattr(config, "get_settings", lambda: _S("secret-token", "42"))

    def boom(url: str, json: dict[str, object], timeout: float) -> httpx.Response:
        raise httpx.ConnectError(f"cannot reach {url}")

    monkeypatch.setattr(alerts.httpx, "post", boom)
    alerts.alert("x", wait=True)
    assert "secret-token" not in caplog.text


def test_client_email_without_user() -> None:
    assert alerts.client_email(None) == "нет"


def test_logging_redacts_telegram_bot_token_in_httpx_logs() -> None:
    import logging

    from app.infrastructure.logging import (
        JsonFormatter,
        SecretRedactionFilter,
        configure_logging,
        redact_secrets,
    )

    sample = (
        'HTTP Request: POST https://api.telegram.org/bot123456:ABC-DEF_xyz/sendMessage '
        '"HTTP/1.1 200 OK"'
    )
    assert "123456:ABC-DEF_xyz" not in redact_secrets(sample)
    assert "/bot[REDACTED]/sendMessage" in redact_secrets(sample)

    rec = logging.LogRecord(
        name="httpx",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="HTTP Request: POST %s",
        args=("https://api.telegram.org/bot999:SECRET_TOK/sendMessage",),
        exc_info=None,
    )
    assert SecretRedactionFilter().filter(rec) is True
    formatted = JsonFormatter().format(rec)
    assert "999:SECRET_TOK" not in formatted
    assert "/bot[REDACTED]/sendMessage" in formatted

    configure_logging("INFO")
    assert logging.getLogger("httpx").level == logging.WARNING
    assert logging.getLogger("httpcore").level == logging.WARNING


def test_daily_funnel_summary_postgres_group_by_uses_matching_expression() -> None:
    from sqlalchemy import create_engine, func, literal_column, select
    from sqlalchemy.dialects import postgresql
    from sqlalchemy.orm import sessionmaker

    from app.application.funnel import service as funnel
    from app.infrastructure.persistence.models import Base, FreePreview, FunnelEvent

    # Проверяем, что PostgreSQL SQL не плодит два разных bind-параметра в SELECT и GROUP BY
    limit_expr = func.coalesce(FreePreview.limit_reason, literal_column("'unknown'"))
    compiled_pg = str(
        select(limit_expr, func.count())
        .group_by(limit_expr)
        .compile(dialect=postgresql.dialect())
    )
    assert "coalesce(free_previews.limit_reason, 'unknown')" in compiled_pg
    assert "GROUP BY coalesce(free_previews.limit_reason, 'unknown')" in compiled_pg

    reason_expr = func.coalesce(FunnelEvent.reason, literal_column("'unknown'"))
    compiled_funnel_pg = str(
        select(reason_expr, func.count(func.distinct(FunnelEvent.visitor_hash)))
        .group_by(reason_expr)
        .compile(dialect=postgresql.dialect())
    )
    assert "coalesce(funnel_events.reason, 'unknown')" in compiled_funnel_pg
    assert "GROUP BY coalesce(funnel_events.reason, 'unknown')" in compiled_funnel_pg

    # И проверяем выполнение на реальной БД (SQLite)
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with sessionmaker(bind=engine)() as session:
        funnel.record(session, "v1", funnel.PHOTO_REJECTED, reason=None)
        funnel.record(session, "v2", funnel.PHOTO_REJECTED, reason="blur")
        summary = alerts.daily_funnel_summary_text(session)
        assert "📊 Сводка за" in summary
        st = funnel.stats(session, "all")
        assert st.photo_reject_reasons == {"unknown": 1, "blur": 1}


def test_call_llm_handles_malformed_json_response(
    monkeypatch: pytest.MonkeyPatch, tmp_path: object
) -> None:
    from pathlib import Path

    import cv2
    import numpy as np

    from app.infrastructure.razbor.engine import pipeline

    img_path = Path(str(tmp_path)) / "face.jpg"
    cv2.imwrite(str(img_path), np.zeros((64, 64, 3), dtype=np.uint8))

    def fake_post(*args: object, **kwargs: object) -> httpx.Response:
        return httpx.Response(
            502,
            content=b"<html>Bad Gateway</html>",
            request=httpx.Request("POST", "https://routerai.ru/api/v1/chat/completions"),
        )

    monkeypatch.setattr(pipeline.httpx, "post", fake_post)
    data, cost = pipeline.call_llm(str(img_path), "prompt")
    assert data is None
    assert cost == 0


def test_safe_alert_wait_true_waits_for_send(monkeypatch: pytest.MonkeyPatch) -> None:
    import time

    finished: list[str] = []
    import app.infrastructure.config as config

    monkeypatch.setattr(config, "get_settings", lambda: _S("t0k", "42"))

    def slow_post(url: str, json: dict[str, object], timeout: float) -> httpx.Response:
        time.sleep(0.05)
        finished.append(str(json["text"]))
        return httpx.Response(200, request=httpx.Request("POST", url))

    monkeypatch.setattr(alerts.httpx, "post", slow_post)
    alerts.safe_alert("✨ Готов бесплатный мини-разбор", wait=True)
    assert finished == ["✨ Готов бесплатный мини-разбор"]
