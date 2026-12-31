"""Implement the three read-only supplier and order tools."""

from uuid import UUID

from pydantic import Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.schemas.chat import Candidate, Source
from app.api.schemas.common import Input, Nonblank
from app.core.text import iso_date, money
from app.models import Material, PurchaseOrder, Supplier
from app.repositories import catalog, purchase_orders
from app.repositories.base import get
from app.tools.base import MAX_SOURCES, NOT_FOUND, ToolResult


class SearchSuppliers(Input):
    name: Nonblank = Field(max_length=80)
    material: str | None = Field(None, max_length=60)


class SupplierArgs(Input):
    supplier_id: UUID


class LastOrder(SupplierArgs):
    material: str | None = Field(None, max_length=60)


class OrderRange(SupplierArgs):
    date_from: str = Field(max_length=10)
    date_to: str = Field(max_length=10)

    @model_validator(mode="after")
    def validate_interval(self):
        start, end = iso_date(self.date_from), iso_date(self.date_to)
        if start is None or end is None or start > end:
            raise ValueError("Use an ascending ISO date range")
        return self


def search_suppliers(
    session: Session, args: SearchSuppliers, selected_material: UUID | None
) -> ToolResult:
    material_ids = resolve_materials(session, args.material, selected_material)
    if args.material and not material_ids:
        return NOT_FOUND
    matches = catalog.search(session, Supplier, args.name, material_ids=material_ids)
    exact = [hit for hit in matches if hit.exact]
    candidates = exact or matches
    if not candidates:
        return NOT_FOUND
    if len(candidates) > 1:
        return ToolResult(
            "ambiguous",
            candidates=[
                Candidate(
                    id=hit.entity.id,
                    label=hit.entity.name,
                    hint=next(iter(hit.entity.aliases), None),
                )
                for hit in candidates
            ],
            candidate_kind="supplier",
        )
    supplier = candidates[0].entity
    return ToolResult("ok", {"supplier": {"supplier_id": str(supplier.id), "name": supplier.name}})


def get_last_purchase_order(
    session: Session, args: LastOrder, selected_material: UUID | None
) -> ToolResult:
    supplier = get(session, Supplier, args.supplier_id)
    material_ids = resolve_materials(session, args.material, selected_material)
    if not supplier or (args.material and not material_ids):
        return NOT_FOUND
    criteria = purchase_orders.order_query().where(PurchaseOrder.supplier_id == supplier.id)
    order = session.scalar(purchase_orders.restrict_materials(criteria, material_ids).limit(1))
    if order is None:
        return NOT_FOUND
    source = make_source(session, order, supplier)
    return ToolResult("ok", source.snapshot, sources=[source])


def get_purchase_orders(session: Session, args: OrderRange, limit: int) -> ToolResult:
    supplier = get(session, Supplier, args.supplier_id)
    if not supplier:
        return NOT_FOUND
    period = (
        PurchaseOrder.tenant_id == supplier.tenant_id,
        PurchaseOrder.supplier_id == supplier.id,
        PurchaseOrder.date.between(iso_date(args.date_from), iso_date(args.date_to)),
    )
    orders = list(session.scalars(purchase_orders.order_query().where(*period).limit(limit)))
    if not orders:
        return NOT_FOUND
    count = session.scalar(select(func.count(PurchaseOrder.id)).where(*period))
    data = {
        "supplier_name": supplier.name,
        "date_from": args.date_from,
        "date_to": args.date_to,
        "count": count,
        "orders": [
            {
                "po_number": order.po_number,
                "date": order.date.isoformat(),
                "currency": order.currency,
                "total": money(order.total),
                "paid": money(order.paid),
                "remaining": money(order.total - order.paid),
            }
            for order in orders
        ],
    }
    return ToolResult(
        "ok",
        data,
        sources=[make_source(session, order, supplier) for order in orders[:MAX_SOURCES]],
        truncated=count > limit,
    )


def resolve_materials(session: Session, query: str | None, selected: UUID | None) -> list[UUID]:
    if selected:
        return [selected]
    if not query:
        return []
    matches = catalog.search(session, Material, query, limit=50)
    return [hit.entity.id for hit in ([hit for hit in matches if hit.exact] or matches)]


def make_source(session: Session, order: PurchaseOrder, supplier: Supplier) -> Source:
    output = purchase_orders.order_output(session, order, supplier)
    return Source(
        type="purchase_order",
        id=order.id,
        ref=order.po_number,
        document_id=order.source_document_id,
        snapshot=purchase_orders.order_snapshot(output),
    )
