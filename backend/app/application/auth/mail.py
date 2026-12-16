"""Mail values, templates and sending port.

Письма в цветах сайта (frontend/app/globals.css): светлый paper, белая карточка,
ink-текст, розовый акцент, жёлтая плашка кода. Тонкие рамки без теней, чтобы
тёмная тема почты не ломала вёрстку. Цвета инлайном: почта не знает CSS-переменных.
"""

from dataclasses import dataclass
from html import escape
from typing import Protocol

BRAND = "MyFace Style"
SITE = "https://myfacestyle.ru"

_PAPER = "#fff6ee"
_CARD = "#ffffff"
_INK = "#1a0a14"
_MUTED = "#5c3d4a"
_ACCENT = "#ff3d7f"
_YELLOW = "#ffe566"
_FONT = "Montserrat,Arial,Helvetica,sans-serif"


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


def _shell(site: str, title: str, body_html: str, footer_note: str) -> str:
    """Общая оболочка письма: логотип, тёмная карточка, подвал."""
    site_e = escape(site.rstrip("/"))
    host = site_e.split("//")[-1]
    return (
        '<!doctype html><html><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<meta name="color-scheme" content="light">'
        '<meta name="supported-color-schemes" content="light">'
        f'</head><body style="margin:0;padding:0;background:{_PAPER}">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
        f'bgcolor="{_PAPER}" style="background:{_PAPER};padding:28px 12px"><tr><td align="center">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
        'style="max-width:460px">'
        f'<tr><td style="padding:0 4px 22px"><img src="{site_e}/mail/logo.png" '
        f'width="150" height="26" alt="{BRAND}" style="display:block;border:0"></td></tr>'
        f'<tr><td bgcolor="{_CARD}" style="background:{_CARD};border-radius:22px;'
        f'border:2px solid {_INK};padding:30px 26px">'
        f'<div style="width:36px;height:4px;background:{_ACCENT};border-radius:2px"></div>'
        f'<div style="font:800 24px/1.2 {_FONT};color:{_INK};margin-top:16px">'
        f"{escape(title)}</div>"
        f"{body_html}"
        f'<div style="font:400 13px/1.5 {_FONT};color:{_MUTED};margin-top:26px">'
        f"{footer_note}</div></td></tr>"
        f'<tr><td style="padding:18px 4px;font:400 12px/1.6 {_FONT};color:{_MUTED}">'
        "Разбор лица и стиля по одной фотографии<br>"
        f'<a href="{site_e}" style="color:{_ACCENT};text-decoration:none;font-weight:700">'
        f"{host}</a>"
        "</td></tr></table></td></tr></table></body></html>"
    )


def login_code_html(code: str, site: str = SITE) -> str:
    body = (
        f'<div style="font:400 15px/1.55 {_FONT};color:{_MUTED};margin-top:10px">'
        "Введите его на сайте. Код действует 10 минут.</div>"
        f'<div style="margin-top:24px;background:{_YELLOW};border-radius:16px;'
        f"border:2px solid {_INK};"
        f"padding:20px 10px;text-align:center;font:800 38px/1 {_FONT};color:{_INK};"
        f'letter-spacing:12px">{escape(code)}</div>'
    )
    return _shell(
        site,
        "Ваш код входа",
        body,
        "Не запрашивали код? Просто удалите письмо: без него в кабинет не войти.",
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
    update: bool = False,
    share_token: str | None = None,
) -> Mail:
    """Письмо клиентке: разбор готов, PDF во вложении и персональная ссылка.

    update: письмо после доплаты, в PDF добавились образы в других оттенках.
    """
    url = (
        f"{site.rstrip('/')}/g/{share_token}"
        if share_token
        else f"{site.rstrip('/')}/orders/{order_id}"
    )
    host = site.split("//")[-1].rstrip("/")
    lead = (
        "Готовы образы в других оттенках. Обновлённый разбор с ними в файле "
        if update
        else "Полный разбор лица и стиля в файле "
    )
    title = "Разбор обновлён" if update else "Ваш разбор готов"
    first = (
        "Готовы образы в других оттенках, они уже в обновлённом разборе.\n\n"
        if update
        else "Ваш персональный разбор лица и стиля готов.\n\n"
    )
    body = (
        f'<div style="font:400 15px/1.55 {_FONT};color:{_MUTED};margin-top:10px">'
        f'{lead}<strong style="color:{_INK};white-space:nowrap">'
        "myfacestyle-razbor.pdf</strong> "
        "во вложении: сохраните его или покажите мастеру.</div>"
        f'<div style="margin-top:24px"><a href="{escape(url)}" '
        f'style="display:inline-block;background:{_ACCENT};color:{_INK};'
        f"border:2px solid {_INK};font:800 15px {_FONT};"
        'text-decoration:none;padding:14px 24px;border-radius:999px">Открыть на сайте</a></div>'
        f'<div style="font:400 13px/1.5 {_FONT};color:{_MUTED};margin-top:14px">'
        "Ссылка открывает разбор без входа, ей можно поделиться.</div>"
    )
    return Mail(
        to=to,
        subject=f"{title} — {BRAND}",
        text=(
            first + "Главное — файл PDF во вложении (myfacestyle-razbor.pdf): "
            "откройте его из письма, сохраните или покажите мастеру.\n\n"
            f"Тот же отчёт на сайте, ссылка открывается без входа:\n{url}\n\n"
            f"{BRAND} — {host}\n"
        ),
        html=_shell(
            site,
            title,
            body,
            "Если письмо пришло по ошибке, просто удалите его.",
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
