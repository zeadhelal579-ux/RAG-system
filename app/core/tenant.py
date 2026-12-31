"""Carry the authenticated identity into every tenant-scoped unit of work."""

from dataclasses import dataclass
from uuid import UUID

from app.core.contract import Permission


@dataclass(frozen=True, slots=True)
class TenantContext:
    tenant_id: UUID
    user_id: UUID
    role: str
    permissions: frozenset[Permission]
    request_id: str
