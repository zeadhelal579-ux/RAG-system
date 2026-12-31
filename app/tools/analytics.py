"""Compute supplier totals and monthly weighted prices from approved purchase orders."""

from datetime import date
from uuid import UUID

from pydantic import Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.schemas.chat import Candidate, Source
from app.api.schemas.common import Input, Nonblank
from app.core.text import money
from app.models import Material, PurchaseOrder, PurchaseOrderItem, Supplier
from app.repositories import catalog, purchase_orders
from app.repositories.base import get
from app.tools.base import NOT_FOUND, ToolResult
from app.tools.purchasing import SupplierArgs


class PriceHistory(Input):
    material: Nonblank = Field(max_length=60)
    months: int = Field(ge=1, le=36, strict=True)


def get_supplier_summary(session: Session, args: SupplierArgs, limit: int) -> ToolResult:
    supplier = get(session, Supplier, args.supplier_id)
    if not supplier:
        return NOT_FOUND
    count, purchases, remaining = session.execute(
        select(
            func.count(PurchaseOrder.id),
            func.sum(PurchaseOrder.total),
            func.sum(PurchaseOrder.total - PurchaseOrder.paid),
        ).where(PurchaseOrder.supplier_id == supplier.id)
    ).one()
    if not count:
        return NOT_FOUND
    statement = (
        line_query(Material.name, PurchaseOrderItem.unit, purchase_orders.weighted_price())
        .where(
            PurchaseOrder.supplier_id == supplier.id,
        )
        .group_by(Material.id, Material.name, PurchaseOrderItem.unit)
        .order_by(
            Material.name,
            Material.id,
            PurchaseOrderItem.unit,
        )
        .limit(limit + 1)
    )
    rows = session.execute(statement).all()
    data = {
        "supplier_name": supplier.name,
        "currency": "EGP",
        "po_count": count,
        "total_purchases": money(purchases),
        "total_remaining": money(remaining),
        "materials": [
            {"material_name": name, "unit": unit, "avg_unit_price": money(price)}
            for name, unit, price in rows[:limit]
        ],
    }
    return ToolResult(
        "ok",
        data,
        sources=[Source(type="supplier_summary", id=supplier.id, ref=supplier.name, snapshot=data)],
        truncated=len(rows) > limit,
    )


def get_price_history(
    session: Session, args: PriceHistory, today: date, limit: int, selected_material: UUID | None
) -> ToolResult:
    if selected_material:
        material = get(session, Material, selected_material)
    else:
        matches = catalog.search(session, Material, args.material)
        candidates = [hit for hit in matches if hit.exact] or matches
        if len(candidates) > 1:
            return ToolResult(
                "ambiguous",
                candidates=[
                    Candidate(id=hit.entity.id, label=hit.entity.name, hint=hit.entity.unit)
                    for hit in candidates
                ],
                candidate_kind="material",
            )
        material = candidates[0].entity if candidates else None
    if material is None:
        return NOT_FOUND
    year, zero_month = divmod(today.year * 12 + today.month - args.months, 12)
    start = date(year, zero_month + 1, 1)
    month = func.to_char(PurchaseOrder.date, "YYYY-MM").label("month")
    statement = (
        line_query(month, Supplier.name, purchase_orders.weighted_price())
        .join(
            Supplier,
            (Supplier.tenant_id == PurchaseOrder.tenant_id)
            & (Supplier.id == PurchaseOrder.supplier_id),
        )
        .where(
            Material.id == material.id,
            PurchaseOrderItem.unit == material.unit,
            PurchaseOrder.date.between(start, today),
        )
        .group_by(month, Supplier.id, Supplier.name)
        .order_by(month.desc(), Supplier.name, Supplier.id)
        .limit(limit + 1)
    )
    rows = session.execute(statement).all()
    if not rows:
        return NOT_FOUND
    data = {
        "material_name": material.name,
        "unit": material.unit,
        "months": args.months,
        "currency": "EGP",
        "series": [
            {"month": period, "supplier_name": name, "avg_unit_price": money(price)}
            for period, name, price in rows[:limit]
        ],
    }
    return ToolResult(
        "ok",
        data,
        sources=[Source(type="price_history", id=material.id, ref=material.name, snapshot=data)],
        truncated=len(rows) > limit,
    )


def line_query(*columns):
    return (
        select(*columns)
        .select_from(PurchaseOrder)
        .join(
            PurchaseOrderItem,
            (PurchaseOrderItem.tenant_id == PurchaseOrder.tenant_id)
            & (PurchaseOrderItem.purchase_order_id == PurchaseOrder.id),
        )
        .join(
            Material,
            (Material.tenant_id == PurchaseOrderItem.tenant_id)
            & (Material.id == PurchaseOrderItem.material_id),
        )
    )
