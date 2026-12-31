"""Map the supplier and material catalogues."""

from sqlalchemy import ARRAY, Index, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, Owned, Updated


class Supplier(Owned, Updated, Base):
    __tablename__ = "suppliers"

    name: Mapped[str] = mapped_column(Text)
    aliases: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    phone: Mapped[str | None] = mapped_column(Text)
    search_text: Mapped[str] = mapped_column(Text)


class Material(Owned, Updated, Base):
    __tablename__ = "materials"

    name: Mapped[str] = mapped_column(Text)
    unit: Mapped[str] = mapped_column(Text)
    search_text: Mapped[str] = mapped_column(Text)


Index("ux_suppliers_tenant_name", Supplier.tenant_id, func.lower(Supplier.name), unique=True)
Index("ux_materials_tenant_name", Material.tenant_id, func.lower(Material.name), unique=True)
for entity in (Supplier, Material):
    Index(
        f"ix_{entity.__tablename__}_search_trgm",
        entity.search_text,
        postgresql_using="gin",
        postgresql_ops={"search_text": "gin_trgm_ops"},
    )
