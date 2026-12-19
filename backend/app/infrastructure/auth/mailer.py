"""Отправка писем через Яндекс Cloud Postbox HTTPS API (SES v2) или SMTP."""

import logging
import smtplib
import ssl
from email import policy
from email.message import EmailMessage
from email.utils import parseaddr

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.application.auth.mail import Mail, Mailer, MailError
from app.application.config import AppConfig
from app.infrastructure.config import get_settings

logger = logging.getLogger(__name__)

_POSTBOX_HOST = "postbox.cloud.yandex.net"


def _build_message(mail: Mail, mail_from: str) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = mail_from
    msg["To"] = mail.to
    msg["Subject"] = mail.subject
    msg.set_content(mail.text)
    if mail.html:
        msg.add_alternative(mail.html, subtype="html")
    for att in mail.attachments:
        msg.add_attachment(
            att.data,
            maintype=att.maintype,
            subtype=att.subtype,
            filename=att.filename,
        )
    return msg


def _resolve_postbox_credentials(s: AppConfig) -> tuple[str, str] | None:
    if s.postbox_access_key_id and s.postbox_secret_access_key:
        key_id = s.postbox_access_key_id.strip()
        secret = s.postbox_secret_access_key.get_secret_value().strip()
        if key_id and secret:
            return key_id, secret
    if (
        s.smtp_host.strip().lower() == _POSTBOX_HOST
        and s.smtp_user
        and s.smtp_user.strip().startswith("YCAJ")
        and s.smtp_password
    ):
        secret = s.smtp_password.get_secret_value().strip()
        if secret:
            return s.smtp_user.strip(), secret
    return None


def _send_via_postbox(
    msg: EmailMessage,
    mail: Mail,
    *,
    mail_from: str,
    endpoint_url: str,
    region: str,
    access_key_id: str,
    secret_access_key: str,
) -> None:
    from_address = parseaddr(mail_from)[1] or mail_from
    try:
        client = boto3.client(
            "sesv2",
            endpoint_url=endpoint_url,
            region_name=region,
            aws_access_key_id=access_key_id,
            aws_secret_access_key=secret_access_key,
            config=Config(connect_timeout=10, read_timeout=20),
        )
        client.send_email(
            FromEmailAddress=from_address,
            Destination={"ToAddresses": [mail.to]},
            Content={"Raw": {"Data": msg.as_bytes(policy=policy.SMTP)}},
        )
    except ClientError as e:
        code = e.response.get("Error", {}).get("Code", "ClientError")
        logger.warning("postbox send failed: code=%s", code)
        raise MailError(type(e).__name__) from e
    except (BotoCoreError, OSError) as e:
        logger.warning("postbox send failed: error=%s", type(e).__name__)
        raise MailError(type(e).__name__) from e


class SmtpMailer:
    def send(self, mail: Mail) -> None:
        s = get_settings()
        msg = _build_message(mail, s.mail_from)

        postbox_creds = _resolve_postbox_credentials(s)
        if postbox_creds is not None:
            access_key_id, secret_access_key = postbox_creds
            _send_via_postbox(
                msg,
                mail,
                mail_from=s.mail_from,
                endpoint_url=s.postbox_endpoint_url,
                region=s.postbox_region,
                access_key_id=access_key_id,
                secret_access_key=secret_access_key,
            )
            return

        try:
            if s.smtp_security == "ssl":
                smtp: smtplib.SMTP = smtplib.SMTP_SSL(
                    s.smtp_host, s.smtp_port, timeout=10, context=ssl.create_default_context()
                )
            else:
                smtp = smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=10)
            with smtp:
                if s.smtp_security == "starttls":
                    smtp.starttls(context=ssl.create_default_context())
                if s.smtp_user and s.smtp_password:
                    smtp.login(s.smtp_user, s.smtp_password.get_secret_value())
                smtp.send_message(msg)
        except (OSError, smtplib.SMTPException) as e:
            raise MailError(type(e).__name__) from e


class MemoryMailer:
    def __init__(self) -> None:
        self.sent: list[Mail] = []

    def send(self, mail: Mail) -> None:
        self.sent.append(mail)


def get_mailer() -> Mailer:
    return SmtpMailer()


class QueuedMailer:
    """Кладёт письмо в очередь: HTTP-запрос не ждёт SMTP."""

    def send(self, mail: Mail) -> None:
        from app.infrastructure.celery_app import enqueue_mail

        try:
            enqueue_mail(mail)
        except Exception as e:
            raise MailError(type(e).__name__) from e


def get_smtp_mailer() -> Mailer:
    return SmtpMailer()


def get_http_mailer() -> Mailer:
    from app.application.config import Environment
    from app.infrastructure.config import get_settings

    if get_settings().environment is Environment.PRODUCTION:
        return QueuedMailer()
    return SmtpMailer()
