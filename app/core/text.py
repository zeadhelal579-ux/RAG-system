"""Normalize Arabic catalogue names, dates and decimal input at business boundaries."""

import re
import unicodedata
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫٬", "01234567890123456789.,")
ARABIC_LETTERS = str.maketrans("أإآٱى", "ااااي")
MARKS = re.compile(r"[\u0640\u064b-\u065f\u0670]")
ISO_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
DECIMAL = re.compile(r"(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]+)?")
MONEY = Decimal("0.01")


def normalize_name(value: str) -> str:
    text = unicodedata.normalize("NFKC", value).translate(DIGITS).translate(ARABIC_LETTERS)
    return " ".join(MARKS.sub("", text).casefold().split())


def decimal_value(value: str | None, scale: int) -> Decimal | None:
    if not value:
        return None
    text = value.translate(DIGITS).strip().replace("\u00a0", " ")
    if " " in text and "," not in text:
        text = text.replace(" ", ",")
    if not DECIMAL.fullmatch(text):
        return None
    number = Decimal(text.replace(",", ""))
    if number >= 10 ** (14 - scale):
        return None
    quantum = Decimal(1).scaleb(-scale)
    if number != number.quantize(quantum):
        return None
    return number.quantize(quantum)


def iso_date(value: str | None) -> date | None:
    if not value or not ISO_DATE.fullmatch(value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def money(value: Decimal) -> str:
    return str(value.quantize(MONEY, rounding=ROUND_HALF_UP))
