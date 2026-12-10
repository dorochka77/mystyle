"""Mail values, templates and sending port.

Письма в теме «Поп v2» (см. docs/design.md и frontend/app/globals.css):
светлый paper, ink-рамки, акцент розовый→оранжевый, Montserrat.
Почтовые клиенты не знают наших CSS-переменных — цвета и шрифты инлайном.
"""

from dataclasses import dataclass
from html import escape
from typing import Protocol

BRAND = "MyFace Style"
SITE = "https://myfacestyle.ru"

# Токены Поп v2 (globals.css) — только для писем, дублируем значения осознанно.
_PAPER = "#fff6ee"
_CARD = "#ffffff"
_RAISED = "#fff3d6"
_INK = "#1a0a14"
_MUTED = "#5c3d4a"
_ACCENT = "#ff3d7f"
_ACCENT2 = "#ff9a3d"
_YELLOW = "#ffe566"
_ON_ACCENT = "#1a0a14"
_DISPLAY = "Montserrat,Arial,Helvetica,sans-serif"
_BODY = "Montserrat,Arial,Helvetica,sans-serif"


@dataclass(frozen=True)
class MailAttachment:
    filename: str
    data: bytes
    maintype: str = "application"
    subtype: str = "pdf"


@dataclass(frozen=True)
class Mail:
    to: str
    subject: str
    text: str
    html: str | None = None
    attachments: tuple[MailAttachment, ...] = ()


class MailError(Exception):
    pass


class Mailer(Protocol):
    def send(self, mail: Mail) -> None: ...


def _digit_cell(d: str) -> str:
    return (
        f'<td style="padding:0 4px"><div style="width:44px;height:56px;line-height:56px;'
        f"text-align:center;font:800 28px {_DISPLAY};color:{_INK};background:{_RAISED};"
        f"border-radius:14px;border:3px solid {_INK};"
        f'box-shadow:0.15rem 0.15rem 0 {_INK}">{escape(d)}</div></td>'
    )


def _shell(site: str, title: str, body_html: str, footer_note: str) -> str:
    """Общая оболочка письма: логотип, карточка с рамкой и тенью, подвал."""
    site_e = escape(site.rstrip("/"))
    host = site_e.split("//")[-1]
    return (
        '<!doctype html><html><head><meta charset="utf-8">'
        '<meta name="color-scheme" content="light">'
        '<meta name="supported-color-schemes" content="light">'
        f'</head><body style="margin:0;background:{_PAPER}">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
        f'style="background:{_PAPER};padding:32px 12px"><tr><td align="center">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
        'style="max-width:480px">'
        f'<tr><td style="padding:0 8px 20px"><img src="{site_e}/mail/logo.png" '
        'width="168" height="30" '
        f'alt="{BRAND}" style="display:block;border:0"></td></tr>'
        f'<tr><td style="background:{_CARD};border-radius:28px;padding:32px 24px;'
        f'border:3px solid {_INK};box-shadow:0.35rem 0.35rem 0 {_INK}">'
        f'<div style="font:900 22px/1.15 {_DISPLAY};color:{_INK};letter-spacing:-0.03em;'
        f'text-transform:uppercase">{escape(title)}</div>'
        f"{body_html}"
        f'<div style="font:500 13px/1.5 {_BODY};color:{_MUTED};margin-top:22px;'
        f'border-top:3px solid {_INK};padding-top:16px">{footer_note}</div></td></tr>'
        f'<tr><td style="padding:18px 8px;font:500 12px/1.5 {_BODY};color:{_MUTED}">'
        f"{BRAND} — разбор лица и стиля по одной фотографии<br>"
        f'<a href="{site_e}" style="color:{_ACCENT};text-decoration:none;font-weight:700">'
        f"{host}</a>"
        "</td></tr></table></td></tr></table></body></html>"
    )


def login_code_html(code: str, site: str = SITE) -> str:
    cells = "".join(_digit_cell(d) for d in code)
    body = (
        f'<div style="font:500 15px/1.5 {_BODY};color:{_MUTED};margin-top:10px">'
        "Введите его на сайте, чтобы продолжить. Код действует 10 минут.</div>"
        '<table role="presentation" cellpadding="0" cellspacing="0" style="margin:26px auto 4px">'
        f"<tr>{cells}</tr></table>"
    )
    return _shell(
        site,
        "Ваш код входа",
        body,
        "Если вы не запрашивали код, просто проигнорируйте письмо — "
        "без кода войти в ваш кабинет нельзя.",
    )


def login_code_mail(to: str, code: str, site: str = SITE) -> Mail:
    return Mail(
        to=to,
        subject=f"Код входа в {BRAND}: {code}",
        text=(
            f"Ваш код входа: {code}\n\n"
            "Он действует 10 минут. Если вы не запрашивали код, просто проигнорируйте письмо.\n\n"
            f"{BRAND} — {site.split('//')[-1].rstrip('/')}\n"
        ),
        html=login_code_html(code, site),
    )


def razbor_ready_mail(
    to: str,
    order_id: str,
    pdf: bytes,
    *,
    site: str = SITE,
) -> Mail:
    """Письмо клиентке: разбор готов, PDF во вложении и ссылка на заказ."""
    url = f"{site.rstrip('/')}/orders/{order_id}"
    host = site.split("//")[-1].rstrip("/")
    body = (
        f'<div style="font:500 15px/1.5 {_BODY};color:{_MUTED};margin-top:10px">'
        f'Персональный разбор — <strong style="color:{_INK}">файл PDF во вложении</strong> '
        "(откройте прямо из письма: сохранить, распечатать или показать мастеру).</div>"
        f'<div style="margin-top:18px;padding:14px 16px;background:{_RAISED};'
        f"border:3px solid {_INK};border-radius:18px;box-shadow:0.2rem 0.2rem 0 {_INK};"
        f'font:700 14px/1.4 {_BODY};color:{_INK}">'
        f'📎 Вложение: <span style="background:{_YELLOW};padding:2px 8px;border-radius:999px">'
        "myfacestyle-razbor.pdf</span></div>"
        f'<div style="font:500 13px/1.5 {_BODY};color:{_MUTED};margin-top:18px">'
        "Если удобнее смотреть в браузере — тот же отчёт на сайте после входа по этой почте:</div>"
        f'<div style="margin-top:12px"><a href="{escape(url)}" '
        f'style="display:inline-block;background:{_CARD};color:{_INK};font:800 13px {_BODY};'
        f"text-decoration:none;text-transform:uppercase;letter-spacing:0.04em;"
        f"padding:12px 18px;border-radius:999px;border:3px solid {_INK};"
        f'box-shadow:0.25rem 0.25rem 0 {_INK}">Открыть на сайте</a></div>'
    )
    return Mail(
        to=to,
        subject=f"Ваш разбор готов — {BRAND}",
        text=(
            "Ваш персональный разбор лица и стиля готов.\n\n"
            "Главное — файл PDF во вложении (myfacestyle-razbor.pdf): "
            "откройте его из письма, сохраните или покажите мастеру.\n\n"
            f"Тот же отчёт на сайте (нужен вход по этой почте):\n{url}\n\n"
            f"{BRAND} — {host}\n"
        ),
        html=_shell(
            site,
            "Ваш разбор готов",
            body,
            "Если письмо пришло по ошибке — просто удалите его.",
        ),
        attachments=(
            MailAttachment(
                filename="myfacestyle-razbor.pdf",
                data=pdf,
                maintype="application",
                subtype="pdf",
            ),
        ),
    )
