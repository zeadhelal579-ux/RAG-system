"""Canonicalize extracted Arabic invoice dates, amounts, and currency labels."""

import re
import unicodedata
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from app.api.schemas.review import Header, ReviewItem, Snapshot
from app.capture.schemas import RawInvoice
from app.capture.validators import HEADER_MONEY, ITEM_SCALES
from app.core.text import DIGITS, decimal_value, iso_date, normalize_name

MARKS = re.compile(r"[\u200e\u200f\u202a-\u202e\u2066-\u2069]")
MONTHS = {
    name: index
    for index, name in enumerate(
        "يناير فبراير مارس ابريل مايو يونيو يوليو اغسطس سبتمبر اكتوبر نوفمبر ديسمبر".split(),
        1,
    )
}
EGP_LABELS = {"egp", "le", "l.e", "ج.م", "جم", "جنيه", "جنيه مصري", "£e"}
NUMBER_WITH_CURRENCY = re.compile(
    r"([0-9][0-9., ]*)\s*(?:egp|le|l\.e\.?|ج\.?\s?م\.?|جنيه(?: مصري)?)?", re.I
)
GROUPS = re.compile(r"[0-9]{1,3}(?:,[0-9]{3})+")


def normalize_invoice(raw: RawInvoice) -> Snapshot:
    header = {name: clean(value) for name, value in raw.model_dump(exclude={"items"}).items()}
    if header["invoice_number"]:
        header["invoice_number"] = header["invoice_number"].translate(DIGITS)
    header["invoice_date"] = normalize_date(header["invoice_date"])
    if label := header["currency"]:
        currency = normalize_name(label).rstrip(".")
        header["currency"] = "EGP" if currency in EGP_LABELS else label.upper()
    for name in HEADER_MONEY:
        header[name] = extracted_decimal(header[name], 2)
    items = []
    for item in raw.items:
        values = {name: clean(value) for name, value in item.model_dump().items()}
        if not any(values.values()):
            continue
        for key, scale in ITEM_SCALES.items():
            values[key] = extracted_decimal(values[key], scale)
        items.append(ReviewItem(**values))
    return Snapshot(header=Header(**header), items=items)


def clean(value: str | None) -> str | None:
    if value is None:
        return None
    return " ".join(MARKS.sub("", unicodedata.normalize("NFC", value)).split()) or None


def normalize_date(value: str | None) -> str | None:
    if not value:
        return None
    text = value.translate(DIGITS)
    if canonical := iso_date(text):
        return canonical.isoformat()
    parts = re.split(r"[-/. ]", normalize_name(text))
    if len(parts) != 3:
        return text
    first, second, third = parts
    if len(first) == 4 and first.isascii() and first.isdecimal():
        year, month, day = first, second, third
    else:
        day, month, year = first, second, third
    if len(year) != 4 or not year.isascii() or not year.isdecimal() or int(year) < 1900:
        return text
    try:
        return date(
            int(year), MONTHS[month] if month in MONTHS else int(month), int(day)
        ).isoformat()
    except ValueError:
        return text


def extracted_decimal(value: str | None, scale: int) -> str | None:
    if value is None:
        return None
    text = value.translate(DIGITS)
    matched = NUMBER_WITH_CURRENCY.fullmatch(text)
    if not matched:
        # Preserve ambiguous and malformed readings for the human reviewer.
        return None if normalize_name(value) in {"غير مذكور", "n/a", "null", "-"} else text
    number = matched[1].strip()
    if "," in number and "." in number and number.rindex(",") > number.rindex("."):
        number = number.translate(str.maketrans({".": ",", ",": "."}))
    elif (
        "," in number
        and "." not in number
        and not GROUPS.fullmatch(number)
        and number.count(",") == 1
    ):
        number = number.replace(",", ".")
    elif number.count(".") > 1 and GROUPS.fullmatch(number.replace(".", ",")):
        number = number.replace(".", ",")
    if amount := decimal_value(number, scale):
        return str(amount)
    # Printed values with more fractional digits are rounded for the database's declared scale.
    whole = number.replace(" ", ",")
    if not re.fullmatch(r"(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]+)?", whole):
        return text
    parsed = Decimal(whole.replace(",", ""))
    if parsed >= 10 ** (14 - scale):
        return text
    rounded = parsed.quantize(Decimal(1).scaleb(-scale), rounding=ROUND_HALF_UP)
    return str(rounded) if rounded < 10 ** (14 - scale) else text
