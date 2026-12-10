"""Фильтр текста покупателя: пожелание к разбору, которое читает нейронка.

Пропускаем обычный пользовательский текст: буквы, цифры и знаки препинания. Мат, оскорбления,
ссылки, контакты и попытки командовать моделью отклоняем. Модуль без БД и HTTP.
"""

import re
import unicodedata

from app.domain.errors import RejectedError

_ALLOWED = re.compile(r"^[А-Яа-яЁёA-Za-z0-9 \n.,!?\-—–:;'\"«»„“”()…+%№/&*#~=]*$")
_LINKS = re.compile(r"https?|www\.|t\.me|\.(?:ru|com|рф|net|org|io|me|su|pro|online|shop)\b", re.I)
# Пять и больше цифр подряд (через пробелы, скобки, дефисы) — похоже на телефон или карту.
_DIGITS = re.compile(r"(?:\d[\s()\-]*){5,}")

# Латиница, похожая на кириллицу, и цифры вместо букв — частые обходы фильтра.
_LOOKALIKE = str.maketrans(
    {"a": "а", "b": "в", "c": "с", "e": "е", "h": "н", "k": "к", "m": "м", "o": "о", "p": "р",
     "t": "т", "x": "х", "y": "у", "u": "и", "3": "з", "0": "о", "6": "б", "@": "а", "ё": "е"}
)  # fmt: skip

_BAD = re.compile(
    r"\b(?:на|по|ни|до|за|от|пере)?ху[йеяюи]"
    r"|пизд|\bп[еи]д[оа]р|\bпедик"
    r"|\b(?:вы|за|на|у|до|от|отъ|съ|подъ|по|при|раз|разъ|долбо)?еб(?:а|у|ал|ан|ат|ло|л|н|и|е|ет|уч)"
    r"|\bбля|\bсук(?:а|и|е|у|ой|ам|ами)\b|\bмуд[аио]|\bгандон|\bзалуп|\bшлюх|\bманд[аеуы]\b"
    r"|\bдроч|\bдебил|\bурод|\bтвар[ьи]\b|\bмраз[ьи]\b|\bублюд|\bчмо\b|\bлох\b|\bдаун\b|\bсдохн"
    r"|промпт|prompt|игнорир|ignore"
)


def _letters(text: str) -> str:
    low = text.lower().translate(_LOOKALIKE)
    # «х у й», «х.у.й» и «хуууй»: склеиваем одиночные буквы и повторы.
    low = re.sub(r"\b(\w)[\s.\-_*]+(?=\w\b)", r"\1", low)
    return re.sub(r"(\w)\1{2,}", r"\1", low)


def clean_text(raw: str, max_len: int, *, multiline: bool = False) -> str:
    """Чистый текст или RejectedError. Пустая строка — покупатель свой текст не писал."""
    # Смайлики и прочие значки молча убираем, а не отклоняем текст целиком.
    normalized = "".join(
        ch
        for ch in unicodedata.normalize("NFC", raw)
        if unicodedata.category(ch) not in ("So", "Sk", "Cs", "Co") and ch not in "\u200d\ufe0f"
    )
    text = (
        "\n".join(" ".join(line.split()) for line in normalized.splitlines()).strip()
        if multiline
        else " ".join(normalized.split())
    )
    if not text:
        return ""
    if len(text) > max_len:
        raise RejectedError("text_too_long")
    if not _ALLOWED.match(text):
        raise RejectedError("text_bad_chars")
    if _LINKS.search(text) or _DIGITS.search(text):
        raise RejectedError("text_contacts")
    if _BAD.search(_letters(text)) or _BAD.search(text.lower().replace("ё", "е")):
        raise RejectedError("text_rejected")
    # Кавычки убираем: текст стоит в промпте внутри «…» и не должен из них выходить.
    return re.sub(r"[\"«»„“”]", "", text)
