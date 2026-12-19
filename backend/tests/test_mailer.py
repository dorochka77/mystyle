"""Тесты отправки писем через Яндекс Cloud Postbox HTTPS API (SES v2) и fallback на SMTP."""

from __future__ import annotations

from email import message_from_bytes, policy
from typing import Any

import pytest
from botocore.exceptions import ClientError, EndpointConnectionError
from pydantic import SecretStr

from app.application.auth.mail import Mail, MailAttachment, MailError
from app.application.receipts.readiness import ReceiptsReadiness
from app.infrastructure.auth import mailer as mailer_mod
from app.infrastructure.config import Settings


class _FakeSesV2Client:
    def __init__(self, *, error: Exception | None = None) -> None:
        self.calls: list[dict[str, Any]] = []
        self._error = error

    def send_email(self, **kwargs: Any) -> dict[str, str]:
        self.calls.append(kwargs)
        if self._error is not None:
            raise self._error
        return {"MessageId": "msg-test-123"}


def test_postbox_https_sends_raw_mime_with_pdf_and_utf8(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = Settings(
        _env_file=None,
        mail_from="MyFace Style <noreply@myfacestyle.ru>",
        postbox_endpoint_url="https://postbox.cloud.yandex.net",
        postbox_region="ru-central1",
        postbox_access_key_id="YCAJE-test-key",
        postbox_secret_access_key=SecretStr("YCM-test-secret"),
    )
    monkeypatch.setattr(mailer_mod, "get_settings", lambda: settings)

    fake_client = _FakeSesV2Client()
    boto_calls: list[tuple[str, dict[str, Any]]] = []

    def fake_boto_client(service: str, **kwargs: Any) -> _FakeSesV2Client:
        boto_calls.append((service, kwargs))
        return fake_client

    monkeypatch.setattr(mailer_mod.boto3, "client", fake_boto_client)

    pdf_bytes = b"%PDF-1.4\n%fake-pdf-content\n%%EOF"
    mail = Mail(
        to="client@yandex.ru",
        subject="Ваш разбор MyFace Style готов",
        text="Привет! Во вложении ваш PDF-отчёт.",
        html="<p>Привет! Во вложении ваш <b>PDF-отчёт</b>.</p>",
        attachments=(
            MailAttachment(
                filename="myfacestyle-razbor.pdf",
                data=pdf_bytes,
                maintype="application",
                subtype="pdf",
            ),
        ),
    )

    mailer_mod.SmtpMailer().send(mail)

    assert len(boto_calls) == 1
    service, client_kwargs = boto_calls[0]
    assert service == "sesv2"
    assert client_kwargs["endpoint_url"] == "https://postbox.cloud.yandex.net"
    assert client_kwargs["region_name"] == "ru-central1"
    assert client_kwargs["aws_access_key_id"] == "YCAJE-test-key"
    assert client_kwargs["aws_secret_access_key"] == "YCM-test-secret"
    assert client_kwargs["config"].connect_timeout == 10
    assert client_kwargs["config"].read_timeout == 20

    assert len(fake_client.calls) == 1
    req = fake_client.calls[0]
    assert req["FromEmailAddress"] == "noreply@myfacestyle.ru"
    assert req["Destination"] == {"ToAddresses": ["client@yandex.ru"]}
    raw_bytes = req["Content"]["Raw"]["Data"]
    assert isinstance(raw_bytes, bytes)
    assert b"\r\n" in raw_bytes

    parsed = message_from_bytes(raw_bytes, policy=policy.default)
    assert parsed["From"] == "MyFace Style <noreply@myfacestyle.ru>"
    assert parsed["To"] == "client@yandex.ru"
    assert parsed["Subject"] == "Ваш разбор MyFace Style готов"

    parts = list(parsed.walk())
    plain = [p for p in parts if p.get_content_type() == "text/plain"]
    html = [p for p in parts if p.get_content_type() == "text/html"]
    pdfs = [p for p in parts if p.get_content_type() == "application/pdf"]
    assert len(plain) == 1
    assert "Во вложении ваш PDF-отчёт." in plain[0].get_content()
    assert len(html) == 1
    assert "<b>PDF-отчёт</b>" in html[0].get_content()
    assert len(pdfs) == 1
    assert pdfs[0].get_filename() == "myfacestyle-razbor.pdf"
    assert pdfs[0].get_payload(decode=True) == pdf_bytes


def test_postbox_https_fallback_from_ycaj_smtp_user(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = Settings(
        _env_file=None,
        smtp_host="postbox.cloud.yandex.net",
        smtp_user="YCAJ-static-from-smtp",
        smtp_password=SecretStr("YCM-secret-from-smtp"),
    )
    monkeypatch.setattr(mailer_mod, "get_settings", lambda: settings)

    fake_client = _FakeSesV2Client()
    captured: dict[str, Any] = {}

    def fake_boto_client(service: str, **kwargs: Any) -> _FakeSesV2Client:
        captured["service"] = service
        captured.update(kwargs)
        return fake_client

    monkeypatch.setattr(mailer_mod.boto3, "client", fake_boto_client)

    mailer_mod.SmtpMailer().send(Mail(to="u@example.com", subject="Код входа", text="123456"))

    assert captured["service"] == "sesv2"
    assert captured["aws_access_key_id"] == "YCAJ-static-from-smtp"
    assert captured["aws_secret_access_key"] == "YCM-secret-from-smtp"
    assert len(fake_client.calls) == 1


def test_postbox_https_client_error_raises_mail_error(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    settings = Settings(
        _env_file=None,
        postbox_access_key_id="YCAJE-test-key",
        postbox_secret_access_key=SecretStr("super-secret-value"),
    )
    monkeypatch.setattr(mailer_mod, "get_settings", lambda: settings)

    err = ClientError(
        {"Error": {"Code": "AccessDeniedException", "Message": "Forbidden"}},
        "SendEmail",
    )
    fake_client = _FakeSesV2Client(error=err)
    monkeypatch.setattr(mailer_mod.boto3, "client", lambda *_a, **_kw: fake_client)

    with (
        caplog.at_level("WARNING"),
        pytest.raises(MailError, match="ClientError"),
    ):
        mailer_mod.SmtpMailer().send(Mail(to="u@example.com", subject="Тест", text="Тест"))

    assert "AccessDeniedException" in caplog.text
    assert "super-secret-value" not in caplog.text
    assert "YCAJE-test-key" not in caplog.text


def test_postbox_https_botocore_error_raises_mail_error(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = Settings(
        _env_file=None,
        postbox_access_key_id="YCAJE-test-key",
        postbox_secret_access_key=SecretStr("YCM-secret"),
    )
    monkeypatch.setattr(mailer_mod, "get_settings", lambda: settings)

    err = EndpointConnectionError(endpoint_url="https://postbox.cloud.yandex.net")
    fake_client = _FakeSesV2Client(error=err)
    monkeypatch.setattr(mailer_mod.boto3, "client", lambda *_a, **_kw: fake_client)

    with pytest.raises(MailError, match="EndpointConnectionError"):
        mailer_mod.SmtpMailer().send(Mail(to="u@example.com", subject="Тест", text="Тест"))


def test_fallback_to_smtp_when_postbox_not_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = Settings(
        _env_file=None,
        smtp_host="localhost",
        smtp_port=1025,
        smtp_security="none",
        smtp_user=None,
        smtp_password=None,
    )
    monkeypatch.setattr(mailer_mod, "get_settings", lambda: settings)

    sent_messages: list[Any] = []

    class _FakeSmtp:
        def __init__(self, host: str, port: int, timeout: int) -> None:
            self.host = host
            self.port = port
            self.timeout = timeout

        def __enter__(self) -> _FakeSmtp:
            return self

        def __exit__(self, *_args: Any) -> None:
            return None

        def send_message(self, msg: Any) -> None:
            sent_messages.append((self.host, self.port, msg))

    def fail_if_boto_called(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("boto3.client should not be called when Postbox is not configured")

    monkeypatch.setattr(mailer_mod.boto3, "client", fail_if_boto_called)
    monkeypatch.setattr(mailer_mod.smtplib, "SMTP", _FakeSmtp)

    mailer_mod.SmtpMailer().send(Mail(to="u@example.com", subject="Код", text="654321"))

    assert len(sent_messages) == 1
    host, port, msg = sent_messages[0]
    assert (host, port) == ("localhost", 1025)
    assert msg["To"] == "u@example.com"
    assert msg["Subject"] == "Код"


def test_receipts_readiness_accepts_postbox_static_keys() -> None:
    settings = Settings(
        _env_file=None,
        npd_inn="123456789012",
        npd_password=SecretStr("lkfl-pass"),
        smtp_user=None,
        smtp_password=None,
        postbox_access_key_id="YCAJE-key",
        postbox_secret_access_key=SecretStr("YCM-secret"),
    )
    readiness = ReceiptsReadiness.from_settings(settings)
    assert readiness.formation_ready is True
    assert readiness.delivery_ready is True
    assert readiness.delivery_missing == ()
