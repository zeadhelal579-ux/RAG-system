"""Insert or preserve deterministic demo rows using an operator-provided password."""

from argparse import ArgumentParser
from datetime import date
from decimal import Decimal
from os import environ

from dotenv import dotenv_values
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.security import PASSWORDS
from app.db.session import Database
from app.models import Material, PurchaseOrder, PurchaseOrderItem, Supplier, Tenant, User
from app.repositories.catalog import search_text
from scripts.seed_data import ACCOUNTS, COMPANIES, MATERIALS, SUPPLIERS, key

DEMO_COMPANIES = ("copper", "nile")
ORDER_DATES = (date(2026, 8, 12), date(2026, 9, 20), date(2026, 11, 3))
SUPPLY_MATERIALS = ((0, 1), (2,), (3,), (4,), (2,))


def insert_missing(session: Session, entity, **values) -> None:
    session.execute(
        insert(entity).values(**values).on_conflict_do_nothing(index_elements=[entity.id])
    )


def seed_company(session: Session, slug: str, password_hash: str) -> None:
    tenant_id = key(slug)
    insert_missing(session, Tenant, id=tenant_id, name=COMPANIES[slug], currency="EGP")
    for handle, (name, role, permissions) in ACCOUNTS.items():
        insert_missing(
            session,
            User,
            id=key(f"{slug}/user/{handle}"),
            tenant_id=tenant_id,
            email=f"{handle}@{slug}.demo",
            display_name=name,
            role=role,
            permissions=permissions,
            password_hash=password_hash,
        )
    for index, (name, unit) in enumerate(MATERIALS):
        insert_missing(
            session,
            Material,
            id=key(f"{slug}/material/{index}"),
            tenant_id=tenant_id,
            name=name,
            unit=unit,
            search_text=search_text(name),
        )
    for index, supplier in enumerate(SUPPLIERS):
        supplier_id = key(f"{slug}/supplier/{index}")
        insert_missing(
            session,
            Supplier,
            id=supplier_id,
            tenant_id=tenant_id,
            name=supplier.name,
            aliases=list(supplier.aliases),
            search_text=search_text(supplier.name, *supplier.aliases),
        )
        for period, day in enumerate(ORDER_DATES):
            sku = SUPPLY_MATERIALS[index][period % len(SUPPLY_MATERIALS[index])]
            _, unit = MATERIALS[sku]
            number, quantity, price, paid = order_amounts(slug, index, period)
            order_key = f"{slug}/order/{index}/{period}"
            order_id = key(order_key)
            insert_missing(
                session,
                PurchaseOrder,
                id=order_id,
                tenant_id=tenant_id,
                supplier_id=supplier_id,
                po_number=number,
                date=day,
                currency="EGP",
                total=quantity * price,
                paid=paid,
            )
            insert_missing(
                session,
                PurchaseOrderItem,
                id=key(order_key + "/line"),
                tenant_id=tenant_id,
                purchase_order_id=order_id,
                material_id=key(f"{slug}/material/{sku}"),
                position=0,
                unit=unit,
                quantity=quantity,
                unit_price=price,
            )


def order_amounts(slug: str, supplier: int, period: int) -> tuple[str, Decimal, Decimal, Decimal]:
    if slug in {"copper", "eval"} and supplier == 0 and period == 2:
        return "2026-0412", Decimal(450), Decimal(280), Decimal(80000)
    multiplier = {"copper": 1, "nile": 2, "eval": 1}[slug]
    number = f"{slug.upper()}-{supplier + 1:02d}{period + 1:02d}"
    quantity = Decimal(20 + 5 * supplier + 8 * period)
    price = Decimal((45 + 20 * supplier + 3 * period) * multiplier)
    return number, quantity, price, quantity * price / 2


def main() -> None:
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--company", choices=(*COMPANIES, "demo"), default="demo")
    arguments = parser.parse_args()
    password = environ.get("DEMO_PASSWORD") or dotenv_values(".env").get("DEMO_PASSWORD")
    if not password or not 10 <= len(password) <= 1024:
        parser.error("Set DEMO_PASSWORD to a password of at least 10 characters")
    database = Database(Settings().database_url.get_secret_value())
    password_hash = PASSWORDS.hash(password)
    companies = DEMO_COMPANIES if arguments.company == "demo" else (arguments.company,)
    with database.system() as session:
        for slug in companies:
            seed_company(session, slug, password_hash)
    database.engine.dispose()
    print("Seeded fictional companies: " + ", ".join(companies))


if __name__ == "__main__":
    main()
