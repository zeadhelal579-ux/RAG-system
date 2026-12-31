"""Append allowlisted audit metadata in the caller's transaction."""

from sqlalchemy import insert
from sqlalchemy.orm import Session

from app.core.tenant import TenantContext
from app.models import AuditLog


def audit(session: Session, action: str, context: TenantContext | None = None, **metadata) -> None:
    if context:
        metadata.update(
            {
                "tenant_id": context.tenant_id,
                "user_id": context.user_id,
                "request_id": context.request_id,
            }
        )
    session.execute(insert(AuditLog).inline().values(action=action, **metadata))
