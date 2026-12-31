"""Map tenants and locally authenticated users."""

from sqlalchemy import ARRAY, CheckConstraint, Index, String, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.contract import ROLE_PRESETS
from app.db.base import Base, Owned, Record, Updated, tenant_key


class Tenant(Record, Base):
    __tablename__ = "tenants"
    __table_args__ = (CheckConstraint("currency = 'EGP'", name="currency"),)

    name: Mapped[str] = mapped_column(Text, unique=True)
    currency: Mapped[str] = mapped_column(String(3), server_default="EGP")


class User(Owned, Updated, Base):
    __tablename__ = "users"
    __table_args__ = (
        tenant_key(),
        CheckConstraint(f"role IN {tuple(ROLE_PRESETS)}", name="role"),
    )

    email: Mapped[str] = mapped_column(Text)
    display_name: Mapped[str] = mapped_column(Text)
    password_hash: Mapped[str] = mapped_column(Text)
    role: Mapped[str] = mapped_column(Text)
    permissions: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")
    is_active: Mapped[bool] = mapped_column(server_default=text("true"))


Index("ux_users_email_lower", func.lower(User.email), unique=True)
