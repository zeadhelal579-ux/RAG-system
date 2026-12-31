"""Load all mappings for application and migration startup."""

from app.db.base import Base as Base
from app.models.audit_log import AuditLog
from app.models.catalog import Material, Supplier
from app.models.conversation import Conversation, Message
from app.models.documents import Document, DocumentChunk, ExtractedField, ExtractionJob, ReviewTask
from app.models.purchasing import PurchaseOrder, PurchaseOrderItem
from app.models.tenancy import Tenant, User

__all__ = [
    "AuditLog",
    "Conversation",
    "Document",
    "DocumentChunk",
    "ExtractedField",
    "ExtractionJob",
    "Material",
    "Message",
    "PurchaseOrder",
    "PurchaseOrderItem",
    "ReviewTask",
    "Supplier",
    "Tenant",
    "User",
]
