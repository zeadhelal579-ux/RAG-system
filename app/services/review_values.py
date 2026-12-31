"""Normalize revision edits and persist approved supply-order lines."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.schemas.review import ReviewUpdate, Snapshot
from app.capture.validators import HEADER_MONEY, ITEM_SCALES, ZERO
from app.core.contract import HEADER_FIELDS, ITEM_FIELDS
from app.core.errors import Problem
from app.core.text import DIGITS, decimal_value, iso_date
from app.models import Document, Material, PurchaseOrder, PurchaseOrderItem, Supplier
from app.repositories import catalog
from app.repositories.base import get


def normalize_changes(session: Session, current: ReviewUpdate, before: Snapshot) -> Snapshot:
    snapshot = Snapshot.model_validate(current.model_dump(exclude={"expected_revision"}))
    issues = []
    if snapshot.supplier_id and not get(session, Supplier, snapshot.supplier_id):
        issues.append({"field": "supplier_id", "issue": "unknown_supplier"})
    selected = {item.material_id for item in snapshot.items if item.material_id}
    known = set(session.scalars(select(Material.id).where(Material.id.in_(selected))))
    for key in HEADER_FIELDS:
        value, old = getattr(snapshot.header, key), getattr(before.header, key)
        text = clean(value)
        if key in HEADER_MONEY:
            text = normalize_number(text, old, f"header.{key}", 2, issues)
        if key == "invoice_date" and text:
            text = text.translate(DIGITS)
            if text != old and iso_date(text) is None:
                issues.append({"field": "header.invoice_date", "issue": "not_a_date"})
        if key == "currency" and text:
            text = text.upper()
        if key == "invoice_number" and text:
            text = text.translate(DIGITS)
        setattr(snapshot.header, key, text)
    for index, item in enumerate(snapshot.items):
        previous = before.items[index] if index < len(before.items) else None
        if item.material_id and item.material_id not in known:
            issues.append({"field": f"items.{index}.material_id", "issue": "unknown_material"})
        for key in ITEM_FIELDS:
            text = clean(getattr(item, key))
            if key in ITEM_SCALES:
                text = normalize_number(
                    text,
                    getattr(previous, key, None),
                    f"items.{index}.{key}",
                    ITEM_SCALES[key],
                    issues,
                )
            setattr(item, key, text)
    if issues:
        raise Problem("VALIDATION_FAILED", issues)
    return snapshot


def clean(value: str | None) -> str | None:
    return (value.strip() or None) if value else None


def normalize_number(
    value: str | None, old: str | None, path: str, scale: int, issues: list
) -> str | None:
    if value is None:
        return None
    parsed = decimal_value(value, scale)
    if parsed is not None:
        return str(parsed)
    if value != old:
        issues.append({"field": path, "issue": "not_a_decimal"})
    return value


def approve_order(
    session: Session, document: Document, snapshot: Snapshot, supplier: Supplier
) -> tuple[PurchaseOrder, Snapshot]:
    header = snapshot.header
    order = PurchaseOrder(
        tenant_id=document.tenant_id,
        supplier_id=supplier.id,
        po_number=header.invoice_number,
        date=iso_date(header.invoice_date),
        currency=header.currency,
        tax_amount=decimal_value(header.tax_amount, 2),
        discount_amount=decimal_value(header.discount_amount, 2),
        total=decimal_value(header.total_amount, 2),
        paid=decimal_value(header.paid_amount, 2) or ZERO,
        source_document_id=document.id,
    )
    session.add(order)
    session.flush()

    material_ids = {item.material_id for item in snapshot.items if item.material_id}
    existing = {
        row.id: row
        for row in session.scalars(select(Material).where(Material.id.in_(material_ids)))
    }
    new = {}
    for name, unit in sorted(
        {
            (item.description, item.unit or "unit")
            for item in snapshot.items
            if item.material_id is None
        },
        key=lambda entry: (entry[0].lower(), *entry),
    ):
        key = name.lower()
        if key not in new:
            new[key] = catalog.get_or_create(session, Material, name=name, unit=unit)
    resolved = snapshot.model_copy(deep=True)
    resolved.supplier_id = supplier.id
    for index, item in enumerate(resolved.items):
        material = existing[item.material_id] if item.material_id else new[item.description.lower()]
        item.material_id = material.id
        session.add(
            PurchaseOrderItem(
                tenant_id=document.tenant_id,
                purchase_order_id=order.id,
                material_id=material.id,
                position=index,
                quantity=decimal_value(item.quantity, 3),
                unit=item.unit or material.unit,
                unit_price=decimal_value(item.unit_price, 2),
            )
        )
    session.flush()
    return order, resolved
