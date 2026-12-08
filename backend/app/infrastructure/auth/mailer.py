"""Отправка писем. В тестах письма складываются в память."""

import smtplib
import ssl
from email.message import EmailMessage

from app.application.auth.mail import Mail, Mailer, MailError
from app.infrastructure.config import get_settings


class SmtpMailer:
    def send(self, mail: Mail) -> None:
        s = get_settings()
        msg = EmailMessage()
        msg["From"] = s.mail_from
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
