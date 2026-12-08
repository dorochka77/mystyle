"""Проверка источника уведомлений платёжки по официальному списку адресов."""

import ipaddress
from collections.abc import Iterable

# Robokassa ResultURL:
# https://docs.robokassa.ru/ru/notifications-and-redirects
ROBOKASSA_NETWORKS: tuple[str, ...] = (
    "185.59.216.65/32",
    "185.59.217.65/32",
)


def trusted_source(address: str | None, networks: Iterable[str]) -> bool:
    if not address:
        return False
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return False
    return any(ip in ipaddress.ip_network(n) for n in networks)
