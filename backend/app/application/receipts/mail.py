"""Plain-text letter with the official FNS receipt link."""

from decimal import Decimal

from app.application.auth.mail import Mail


def _amount(kopecks: int) -> str:
    value = Decimal(kopecks) / 100
    return f"{value:.2f}".replace(".", ",") + " ₽"


def receipt_mail(*, to: str, service_name: str, amount_kopecks: int, receipt_url: str) -> Mail:
    return Mail(
        to=to,
        subject="Чек по оплате MyFace Style",
        text=(
            "Ваш чек по оплате в MyFace Style сформирован в сервисе «Мой налог».\n\n"
            f"Услуга: {service_name}\n"
            f"Сумма: {_amount(amount_kopecks)}\n\n"
            f"Открыть чек: {receipt_url}\n"
        ),
    )
