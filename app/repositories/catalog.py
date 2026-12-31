"""Search normalized Arabic names with PostgreSQL trigram scoring."""

from collections.abc import Sequence
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import case, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.text import normalize_name
from app.models import Material, PurchaseOrder, PurchaseOrderItem, Supplier

FUZZY_THRESHOLD = 0.4


@dataclass(frozen=True)
class Match:
    entity: Supplier | Material
    exact: bool


def search(
    session: Session,
    model: type[Supplier] | type[Material],
    query: str,
    *,
    limit: int = 10,
    material_ids: Sequence[UUID] = (),
) -> list[Match]:
    key = normalize_name(query)
    if not key:
        return []
    term = key.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    aliases = func.string_to_array(model.search_text, "\n")
    exact = func.array_position(aliases, key).is_not(None)
    partial = model.search_text.like(f"%{term}%", escape="\\")
    indexed = model.search_text.bool_op("%")(key)
    score = func.greatest(
        func.similarity(model.search_text, key), func.word_similarity(key, model.search_text)
    )
    eligible = exact | partial | (indexed & (score >= FUZZY_THRESHOLD))
    statement = select(model, exact).where(eligible)
    if model is Supplier and material_ids:
        supplied = (
            select(PurchaseOrder.supplier_id)
            .join(
                PurchaseOrderItem,
                (PurchaseOrderItem.tenant_id == PurchaseOrder.tenant_id)
                & (PurchaseOrderItem.purchase_order_id == PurchaseOrder.id),
            )
            .where(PurchaseOrderItem.material_id.in_(material_ids))
        )
        statement = statement.where(Supplier.id.in_(supplied))
    statement = statement.order_by(
        exact.desc(),
        case((partial, 1), else_=0).desc(),
        score.desc(),
        model.name,
        model.id,
    ).limit(limit)
    return [Match(entity, is_exact) for entity, is_exact in session.execute(statement)]


def search_text(*names: str) -> str:
    return "\n".join(dict.fromkeys(normalize_name(name) for name in names))


def get_or_create(session: Session, model: type[Supplier] | type[Material], *, name: str, **fields):
    tenant_id = session.info["tenant_id"]
    statement = (
        insert(model)
        .values(
            tenant_id=tenant_id,
            name=name,
            search_text=search_text(name),
            **fields,
        )
        .on_conflict_do_nothing(index_elements=[model.tenant_id, func.lower(model.name)])
    )
    session.execute(statement)
    return session.scalar(select(model).where(func.lower(model.name) == func.lower(name)))
