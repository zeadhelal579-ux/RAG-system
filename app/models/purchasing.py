"""Map approved supply orders and their decimal-valued line items."""

from datetime import date as Date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Computed,
    Index,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, Owned, Updated, reference, tenant_key


class PurchaseOrder(Owned, Updated, Base):
    __tablename__ = "purchase_orders"
    __table_args__ = (
        tenant_key(),
        reference("supplier_id", "suppliers"),
        reference("source_document_id", "documents"),
        CheckConstraint("currency = 'EGP'", name="currency"),
        CheckConstraint("paid >= 0 AND paid <= total AND total >= 0", name="amounts"),
        CheckConstraint("tax_amount >= 0 AND discount_amount >= 0", name="adjustments"),
    )

    supplier_id: Mapped[UUID]
    po_number: Mapped[str] = mapped_column(Text)
    date: Mapped[Date]
    currency: Mapped[str] = mapped_column(String(3))
    tax_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    discount_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    total: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    paid: Mapped[Decimal] = mapped_column(Numeric(14, 2), server_default="0")
    status: Mapped[str] = mapped_column(
        Text,
        Computed("CASE WHEN paid >= total THEN 'paid' ELSE 'open' END", persisted=True),
    )
    source_document_id: Mapped[UUID | None]


class PurchaseOrderItem(Owned, Base):
    __tablename__ = "purchase_order_items"
    __table_args__ = (
        tenant_key(),
        reference("purchase_order_id", "purchase_orders", ondelete="CASCADE"),
        reference("material_id", "materials"),
        UniqueConstraint("tenant_id", "purchase_order_id", "position"),
        CheckConstraint("position >= 0 AND quantity > 0 AND unit_price >= 0", name="values"),
    )

    purchase_order_id: Mapped[UUID]
    material_id: Mapped[UUID]
    position: Mapped[int] = mapped_column(SmallInteger)
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 3))
    unit: Mapped[str] = mapped_column(Text)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(14, 2))


Index(
    "ux_po_tenant_source_document",
    PurchaseOrder.tenant_id,
    PurchaseOrder.source_document_id,
    unique=True,
    postgresql_where=PurchaseOrder.source_document_id.is_not(None),
)
Index(
    "ix_po_tenant_supplier_date",
    PurchaseOrder.tenant_id,
    PurchaseOrder.supplier_id,
    PurchaseOrder.date.desc(),
)
Index(
    "ix_po_tenant_supplier_number_date",
    PurchaseOrder.tenant_id,
    PurchaseOrder.supplier_id,
    PurchaseOrder.po_number,
    PurchaseOrder.date,
)
Index("ix_poi_tenant_material", PurchaseOrderItem.tenant_id, PurchaseOrderItem.material_id)
Index("ix_poi_tenant_po", PurchaseOrderItem.tenant_id, PurchaseOrderItem.purchase_order_id)
