"""Read tenant-scoped orders and project approved amounts without floating-point arithmetic."""

from collections.abc import Sequence
from datetime import date
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.schemas.review import EntityOption, OrderItemOut, PurchaseOrderOut
from app.core.text import money
from app.models import Material, PurchaseOrder, PurchaseOrderItem, Supplier


def order_query():
    return select(PurchaseOrder).order_by(
        PurchaseOrder.date.desc(),
        PurchaseOrder.created_at.desc(),
        PurchaseOrder.id.desc(),
    )


def restrict_materials(statement, material_ids: Sequence[UUID]):
    if not material_ids:
        return statement
    matched = select(PurchaseOrderItem.purchase_order_id).where(
        PurchaseOrderItem.material_id.in_(material_ids),
        PurchaseOrderItem.tenant_id == PurchaseOrder.tenant_id,
    )
    return statement.where(PurchaseOrder.id.in_(matched))


def find_duplicate(
    session: Session, supplier_id: UUID, key: tuple[str, date, UUID]
) -> PurchaseOrder | None:
    number, issue_date, document_id = key
    return session.scalar(
        order_query()
        .where(
            PurchaseOrder.supplier_id == supplier_id,
            PurchaseOrder.po_number == number,
            PurchaseOrder.date == issue_date,
            PurchaseOrder.source_document_id.is_distinct_from(document_id),
        )
        .limit(1)
    )


def lines(session: Session, order_id: UUID):
    statement = (
        select(PurchaseOrderItem, Material)
        .join(
            Material,
            (Material.tenant_id == PurchaseOrderItem.tenant_id)
            & (Material.id == PurchaseOrderItem.material_id),
        )
        .where(PurchaseOrderItem.purchase_order_id == order_id)
        .order_by(PurchaseOrderItem.position)
    )
    return session.execute(statement).all()


def order_output(session: Session, order: PurchaseOrder, supplier: Supplier) -> PurchaseOrderOut:
    return PurchaseOrderOut(
        id=order.id,
        po_number=order.po_number,
        date=order.date,
        currency=order.currency,
        supplier=EntityOption(id=supplier.id, name=supplier.name),
        tax_amount=money(order.tax_amount) if order.tax_amount is not None else None,
        discount_amount=money(order.discount_amount) if order.discount_amount is not None else None,
        total=money(order.total),
        paid=money(order.paid),
        remaining=money(order.total - order.paid),
        source_document_id=order.source_document_id,
        items=[
            OrderItemOut(
                id=item.id,
                material=EntityOption(id=material.id, name=material.name),
                unit=item.unit,
                quantity=f"{item.quantity:.3f}",
                unit_price=money(item.unit_price),
                line_total=money(item.quantity * item.unit_price),
            )
            for item, material in lines(session, order.id)
        ],
    )


def order_snapshot(output: PurchaseOrderOut) -> dict:
    return {
        "po_number": output.po_number,
        "date": output.date.isoformat(),
        "supplier_name": output.supplier.name,
        "currency": output.currency,
        "total": output.total,
        "paid": output.paid,
        "remaining": output.remaining,
        "items": [
            {
                "material_name": item.material.name,
                "unit": item.unit,
                "quantity": item.quantity,
                "unit_price": item.unit_price,
                "line_total": item.line_total,
            }
            for item in output.items
        ],
    }


def weighted_price():
    return func.sum(PurchaseOrderItem.quantity * PurchaseOrderItem.unit_price) / func.nullif(
        func.sum(PurchaseOrderItem.quantity),
        0,
    )
