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
