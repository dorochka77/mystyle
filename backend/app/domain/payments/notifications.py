"""Проверка источника уведомлений ЮKassa по официальному списку адресов.

Список из документации ЮKassa, раздел «Входящие уведомления» → «Проверка IP-адреса»:
https://yookassa.ru/developers/using-api/webhooks
"""

import ipaddress
from collections.abc import Iterable

YOOKASSA_NETWORKS: tuple[str, ...] = (
    "185.71.76.0/27",
    "185.71.77.0/27",
    "77.75.153.0/25",
    "77.75.156.11/32",
    "77.75.156.35/32",
    "77.75.154.128/25",
    "2a02:5180::/32",
)


def trusted_source(address: str | None, networks: Iterable[str] = YOOKASSA_NETWORKS) -> bool:
    if not address:
        return False
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    return any(ip in ipaddress.ip_network(n) for n in networks)
