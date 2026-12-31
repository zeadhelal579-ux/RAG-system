"""Own short database transactions and enforce tenant scoping in ORM sessions."""

from collections.abc import Iterator
from contextlib import contextmanager
from itertools import chain
from uuid import UUID

from sqlalchemy import create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker, with_loader_criteria

from app.db.base import Owned


class ScopedSession(Session):
    pass


@event.listens_for(ScopedSession, "do_orm_execute")
def scope_statement(state):
    tenant_id = state.session.info["tenant_id"]
    if state.is_select or state.is_update or state.is_delete:
        state.statement = state.statement.options(
            with_loader_criteria(
                Owned, lambda entity: entity.tenant_id == tenant_id, include_aliases=True
            )
        )


@event.listens_for(ScopedSession, "before_flush")
def check_writes(session, _context, _instances):
    tenant_id = session.info["tenant_id"]
    for row in chain(session.new, session.dirty, session.deleted):
        if not isinstance(row, Owned) or row.tenant_id != tenant_id:
            raise ValueError("Scoped transaction attempted an out-of-scope write")


class Database:
    def __init__(self, url: str):
        connection_url = make_url(url)
        options = connection_url.query.get("options", "")
        self.engine = create_engine(
            connection_url,
            pool_pre_ping=True,
            pool_timeout=2,
            hide_parameters=True,
            connect_args={
                "connect_timeout": 2,
                "options": f"{options} -c timezone=UTC -c statement_timeout=5000",
            },
        )
        self._scoped = sessionmaker(self.engine, class_=ScopedSession, expire_on_commit=False)
        self._system = sessionmaker(self.engine, expire_on_commit=False)

    @contextmanager
    def tenant(self, tenant_id: UUID) -> Iterator[Session]:
        with self._scoped(info={"tenant_id": tenant_id}) as session, session.begin():
            yield session

    @contextmanager
    def system(self) -> Iterator[Session]:
        with self._system.begin() as session:
            yield session
