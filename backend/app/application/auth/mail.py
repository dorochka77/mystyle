"""Mail values, templates and sending port."""

from dataclasses import dataclass
from html import escape
from typing import Protocol

BRAND = "MyFace Style"
SITE = "https://myfacestyle.ru"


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


# Цвета темы «Кино»: почтовые клиенты не знают наших CSS-переменных и шрифтов,
# поэтому всё инлайном, а шрифт с запасным Arial.
_PAPER, _CARD, _RAISED, _LINE = "#0d0c0b", "#181614", "#221f1c", "#2e2a26"
_INK, _MUTED, _ACCENT = "#f5efe6", "#a0968a", "#ff6a3d"
_DISPLAY = "Unbounded,Arial,sans-serif"
_BODY = "Manrope,Arial,sans-serif"


def _digit_cell(d: str) -> str:
    return (
        '<td style="padding:0 4px"><div style="width:44px;height:56px;line-height:56px;'
        f"text-align:center;font:700 30px {_DISPLAY};color:{_INK};background:{_RAISED};"
        f'border-radius:12px;border-bottom:3px solid {_ACCENT}">{escape(d)}</div></td>'
    )


def login_code_html(code: str, site: str = SITE) -> str:
    cells = "".join(_digit_cell(d) for d in code)
    site = escape(site.rstrip("/"))
    return (
        '<!doctype html><html><head><meta charset="utf-8">'
        '<meta name="color-scheme" content="dark">'
        '<meta name="supported-color-schemes" content="dark">'
        f'</head><body style="margin:0;background:{_PAPER}">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
        f'style="background:{_PAPER};padding:32px 12px"><tr><td align="center">'
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
        'style="max-width:480px">'
        f'<tr><td style="padding:0 8px 20px"><img src="{site}/mail/logo.png" '
        'width="150" height="33" '
        f'alt="{BRAND}" style="display:block;border:0"></td></tr>'
        f'<tr><td style="background:{_CARD};border-radius:22px;padding:32px 24px;'
        f'border:1px solid {_LINE}">'
        f'<div style="font:600 24px/1.2 {_DISPLAY};color:{_INK};letter-spacing:-0.02em">'
        "Ваш код входа</div>"
        f'<div style="font:400 15px/1.5 {_BODY};color:{_MUTED};margin-top:10px">'
        "Введите его на сайте, чтобы продолжить. Код действует 10 минут.</div>"
        '<table role="presentation" cellpadding="0" cellspacing="0" style="margin:26px auto 4px">'
        f"<tr>{cells}</tr></table>"
        f'<div style="font:400 13px/1.5 {_BODY};color:{_MUTED};margin-top:22px;'
        f'border-top:1px solid {_LINE};padding-top:16px">Если вы не запрашивали код, просто '
        "проигнорируйте письмо — без кода войти в ваш кабинет нельзя.</div></td></tr>"
        f'<tr><td style="padding:18px 8px;font:400 12px/1.5 {_BODY};color:{_MUTED}">'
        f"{BRAND} — разбор лица и стиля по одной фотографии<br>"
        f'<a href="{site}" style="color:{_ACCENT};text-decoration:none">{site.split("//")[-1]}</a>'
        "</td></tr></table></td></tr></table></body></html>"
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
    return Mail(
        to=to,
        subject=f"Ваш разбор готов — {BRAND}",
        text=(
            "Ваш персональный разбор лица и стиля готов.\n\n"
            f"PDF во вложении. Открыть на сайте (нужен вход по этой почте):\n{url}\n\n"
            f"{BRAND} — {host}\n"
        ),
        html=(
            '<!doctype html><html><head><meta charset="utf-8"></head>'
            f'<body style="margin:0;background:{_PAPER}">'
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
            f'style="background:{_PAPER};padding:32px 12px"><tr><td align="center">'
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
            'style="max-width:480px">'
            f'<tr><td style="padding:0 8px 20px"><img src="{escape(site.rstrip("/"))}/mail/logo.png" '
            'width="150" height="33" '
            f'alt="{BRAND}" style="display:block;border:0"></td></tr>'
            f'<tr><td style="background:{_CARD};border-radius:22px;padding:32px 24px;'
            f'border:1px solid {_LINE}">'
            f'<div style="font:600 24px/1.2 {_DISPLAY};color:{_INK};letter-spacing:-0.02em">'
            "Ваш разбор готов</div>"
            f'<div style="font:400 15px/1.5 {_BODY};color:{_MUTED};margin-top:10px">'
            "PDF с образами во вложении. На сайте можно открыть тот же отчёт после входа "
            "по этой почте.</div>"
            f'<div style="margin-top:22px"><a href="{escape(url)}" '
            f'style="display:inline-block;background:{_ACCENT};color:{_PAPER};'
            f'font:600 15px {_BODY};text-decoration:none;padding:12px 18px;border-radius:12px">'
            "Открыть разбор</a></div>"
            f'<div style="font:400 13px/1.5 {_BODY};color:{_MUTED};margin-top:22px;'
            f'border-top:1px solid {_LINE};padding-top:16px">'
            "Если письмо пришло по ошибке — просто удалите его.</div></td></tr>"
            f'<tr><td style="padding:18px 8px;font:400 12px/1.5 {_BODY};color:{_MUTED}">'
            f"{BRAND} — разбор лица и стиля по одной фотографии<br>"
            f'<a href="{escape(site.rstrip("/"))}" style="color:{_ACCENT};text-decoration:none">'
            f"{escape(host)}</a></td></tr></table></td></tr></table></body></html>"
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
