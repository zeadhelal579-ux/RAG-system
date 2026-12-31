"""Define permissions, states, validation flags, and the shared route catalog."""

from enum import StrEnum


class Permission(StrEnum):
    ASK = "ask_data"
    ANALYTICS = "view_analytics"
    VIEW = "view_documents"
    UPLOAD = "upload_documents"
    REVIEW = "review_extractions"
    REQUEST = "request_documents"
    APPROVE = "approve_documents"


class DocumentType(StrEnum):
    PURCHASE_INVOICE = "purchase_invoice"
    CONTRACT = "contract"


ROLE_PRESETS = {
    "manager": [Permission.ASK, Permission.ANALYTICS, Permission.VIEW, Permission.REQUEST],
    "reviewer": [Permission.VIEW, Permission.UPLOAD, Permission.REVIEW],
    "approver": [Permission.VIEW, Permission.APPROVE],
    "limited": [Permission.ASK],
}


class DocumentStatus(StrEnum):
    UPLOADED = "uploaded"
    EXTRACTING = "extracting"
    NEEDS_REVIEW = "needs_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    FAILED = "failed"
    INDEXED = "indexed"
    SUPERSEDED = "superseded"


class FailureCode(StrEnum):
    LLM_UNAVAILABLE = "LLM_UNAVAILABLE"
    INVALID_MODEL_OUTPUT = "INVALID_MODEL_OUTPUT"
    INTERNAL_ERROR = "INTERNAL_ERROR"
    NO_SEARCHABLE_TEXT = "NO_SEARCHABLE_TEXT"
    CONTRACT_VERSION_CONFLICT = "CONTRACT_VERSION_CONFLICT"


EDITABLE = frozenset((DocumentStatus.NEEDS_REVIEW, DocumentStatus.FAILED))
DOCUMENT_TRANSITIONS = {
    DocumentStatus.UPLOADED: {DocumentStatus.EXTRACTING},
    DocumentStatus.EXTRACTING: {
        DocumentStatus.NEEDS_REVIEW,
        DocumentStatus.FAILED,
        DocumentStatus.INDEXED,
    },
    DocumentStatus.NEEDS_REVIEW: {DocumentStatus.APPROVED, DocumentStatus.REJECTED},
    DocumentStatus.FAILED: {
        DocumentStatus.UPLOADED,
        DocumentStatus.APPROVED,
        DocumentStatus.REJECTED,
    },
    DocumentStatus.INDEXED: {DocumentStatus.SUPERSEDED},
}

HEADER_FIELDS = (
    "supplier_name",
    "invoice_number",
    "invoice_date",
    "currency",
    "tax_amount",
    "discount_amount",
    "total_amount",
    "paid_amount",
)
ITEM_FIELDS = ("description", "quantity", "unit", "unit_price", "line_total")
FLAG_SEVERITY = {
    "FIELD_MISSING": "blocking",
    "DATE_INVALID": "blocking",
    "DATE_FUTURE": "blocking",
    "CURRENCY_UNSUPPORTED": "blocking",
    "SUM_MISMATCH": "blocking",
    "LINE_TOTAL_MISMATCH": "blocking",
    "PAID_EXCEEDS_TOTAL": "blocking",
    "SUPPLIER_AMBIGUOUS": "blocking",
    "SUPPLIER_UNKNOWN": "warning",
    "MATERIAL_UNKNOWN": "warning",
    "DUPLICATE_PO_KEY": "warning",
    "UNIT_MISMATCH": "warning",
}
TOOL_PERMISSIONS = {
    "search_suppliers": Permission.ASK,
    "get_last_purchase_order": Permission.ASK,
    "get_purchase_orders": Permission.ASK,
    "get_supplier_summary": Permission.ANALYTICS,
    "get_price_history": Permission.ANALYTICS,
    "search_documents": Permission.VIEW,
}
SSE_EVENTS = ("start", "status", "token", "clarification", "sources", "done", "error")
API_CATALOG = (
    ("API-01", "POST", "/auth/login", None),
    ("API-02", "GET", "/auth/me", "authenticated"),
    ("API-03", "GET", "/health", None),
    ("API-04", "POST", "/chat", Permission.ASK),
    ("API-05", "GET", "/conversations", Permission.ASK),
    ("API-06", "GET", "/conversations/{conversation_id}", Permission.ASK),
    ("API-07", "POST", "/documents", Permission.UPLOAD),
    ("API-08", "GET", "/documents", Permission.VIEW),
    ("API-09", "GET", "/documents/{document_id}", Permission.VIEW),
    ("API-10", "GET", "/documents/{document_id}/file", Permission.VIEW),
    ("API-11", "POST", "/documents/{document_id}/reprocess", Permission.UPLOAD),
    ("API-12", "GET", "/review/{document_id}", Permission.REVIEW),
    ("API-13", "PUT", "/review/{document_id}/fields", Permission.REVIEW),
    ("API-14", "POST", "/review/{document_id}/approve", Permission.REVIEW),
    ("API-15", "POST", "/review/{document_id}/reject", Permission.REVIEW),
    ("API-16", "GET", "/suppliers", Permission.REVIEW),
    ("API-17", "GET", "/materials", Permission.REVIEW),
)
