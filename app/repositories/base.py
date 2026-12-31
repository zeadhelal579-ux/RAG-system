"""Provide parameterized queries for tenant-owned records and paginated results."""

from typing import TypeVar
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.schemas.common import Pagination
from app.db.base import Owned

Row = TypeVar("Row", bound=Owned)


def get(session: Session, model: type[Row], row_id: UUID) -> Row | None:
    return session.scalar(select(model).where(model.id == row_id))


def page_rows(session: Session, statement, paging: Pagination, ordering):
    total = session.scalar(select(func.count()).select_from(statement.subquery()))
    rows = session.execute(
        statement.order_by(*ordering).offset(paging.offset).limit(paging.page_size)
    ).all()
    return rows, total
