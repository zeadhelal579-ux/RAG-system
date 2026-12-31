"""Define document status payloads shared by upload, listing, and review routes."""

from uuid import UUID

from pydantic import BaseModel

from app.api.schemas.common import FlagCounts, Timestamp
from app.core.contract import DocumentStatus, DocumentType, FailureCode


class Uploader(BaseModel):
    id: UUID
    display_name: str


class DocumentOut(BaseModel):
    id: UUID
    type: DocumentType
    filename: str
    status: DocumentStatus
    failure_code: FailureCode | None
    flags_summary: FlagCounts | None
    purchase_order_id: UUID | None
    uploaded_by: Uploader
    created_at: Timestamp
    updated_at: Timestamp
