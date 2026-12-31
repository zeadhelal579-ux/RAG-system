"""Apply V1 financial and catalogue checks without database or model calls."""

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from uuid import UUID

from app.api.schemas.review import Check, Duplicate, ReviewItem, Snapshot, Validation
from app.core.contract import FLAG_SEVERITY
from app.core.text import MONEY, decimal_value, iso_date, money, normalize_name

REQUIRED_HEADER = ("supplier_name", "invoice_number", "invoice_date", "currency", "total_amount")
REQUIRED_ITEM = ("description", "quantity", "unit_price")
HEADER_MONEY = ("tax_amount", "discount_amount", "total_amount", "paid_amount")
ITEM_SCALES = {"quantity": 3, "unit_price": 2, "line_total": 2}
ZERO = Decimal(0)


@dataclass(frozen=True)
class ValidationContext:
    today: date
    currency: str
    supplier_has_candidates: bool
    material_units: dict[UUID, str]
    duplicate: Duplicate | None


@dataclass
class Findings:
    fields: dict[tuple[int | None, str], list[str]] = field(default_factory=dict)

    def add(self, code: str, key: str, index: int | None = None) -> None:
        self.fields.setdefault((index, key), []).append(code)

    def summary(self) -> Validation:
        flags = [code for codes in self.fields.values() for code in codes]
        blocking = sum(FLAG_SEVERITY[code] == "blocking" for code in flags)
        return Validation(
            blocking=blocking,
            warnings=len(flags) - blocking,
            checks=[
                Check(code=code, severity=severity, ok=code not in flags)
                for code, severity in FLAG_SEVERITY.items()
            ],
        )


def validate(snapshot: Snapshot, context: ValidationContext) -> Findings:
    result = Findings()
    header = snapshot.header
    for key in REQUIRED_HEADER:
        if not getattr(header, key):
            result.add("FIELD_MISSING", key)
    invoice_date = iso_date(header.invoice_date)
    if header.invoice_date and invoice_date is None:
        result.add("DATE_INVALID", "invoice_date")
    if invoice_date is not None and invoice_date > context.today:
        result.add("DATE_FUTURE", "invoice_date")
    if header.currency and header.currency != context.currency:
        result.add("CURRENCY_UNSUPPORTED", "currency")
    if header.supplier_name and snapshot.supplier_id is None:
        code = "SUPPLIER_AMBIGUOUS" if context.supplier_has_candidates else "SUPPLIER_UNKNOWN"
        result.add(code, "supplier_name")
    if context.duplicate:
        result.add("DUPLICATE_PO_KEY", "invoice_number")
    if not snapshot.items:
        result.add("FIELD_MISSING", "items")
    amounts = [
        check_item(item, index, context.material_units, result)
        for index, item in enumerate(snapshot.items)
    ]
    check_totals(snapshot, amounts, result)
    return result


def check_item(
    item: ReviewItem, index: int, units: dict[UUID, str], result: Findings
) -> Decimal | None:
    for key in REQUIRED_ITEM:
        if not getattr(item, key):
            result.add("FIELD_MISSING", key, index)
    quantity, price = decimal_value(item.quantity, 3), decimal_value(item.unit_price, 2)
    if item.quantity and (quantity is None or quantity <= 0):
        result.add("LINE_TOTAL_MISMATCH", "quantity", index)
    if item.unit_price and price is None:
        result.add("LINE_TOTAL_MISMATCH", "unit_price", index)
    if item.description and item.material_id is None:
        result.add("MATERIAL_UNKNOWN", "description", index)
    catalogue_unit = units.get(item.material_id)
    if catalogue_unit and item.unit and normalize_name(item.unit) != normalize_name(catalogue_unit):
        result.add("UNIT_MISMATCH", "unit", index)
    line = Decimal(money(quantity * price)) if quantity is not None and price is not None else None
    stated_line = decimal_value(item.line_total, 2)
    if item.line_total and (
        stated_line is None or (line is not None and abs(line - stated_line) > MONEY)
    ):
        result.add("LINE_TOTAL_MISMATCH", "line_total", index)
    return line


def check_totals(snapshot: Snapshot, lines: list[Decimal | None], result: Findings) -> None:
    amounts = {key: decimal_value(getattr(snapshot.header, key), 2) for key in HEADER_MONEY}
    for key, amount in amounts.items():
        if getattr(snapshot.header, key) and amount is None:
            result.add("SUM_MISMATCH", key)
    total = amounts["total_amount"]
    if total is None:
        return
    paid = amounts["paid_amount"]
    if paid is not None and paid > total:
        result.add("PAID_EXCEEDS_TOTAL", "paid_amount")
    if lines and all(line is not None for line in lines):
        expected = (
            sum(lines, ZERO)
            + (amounts["tax_amount"] or ZERO)
            - (amounts["discount_amount"] or ZERO)
        )
        if abs(expected - total) > MONEY * (len(lines) + 1):
            result.add("SUM_MISMATCH", "total_amount")
