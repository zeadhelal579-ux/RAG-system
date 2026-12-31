"""Map original invoices, extraction jobs, immutable field readings and review drafts."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    ARRAY,
    CheckConstraint,
    DateTime,
    Float,
    Index,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.contract import HEADER_FIELDS, ITEM_FIELDS, DocumentStatus, DocumentType, FailureCode
from app.db.base import Base, Owned, Updated, reference, tenant_key

DUPLICATE_FILE_CONSTRAINT = "uq_documents_tenant_id_sha256"


class Document(Owned, Updated, Base):
    __tablename__ = "documents"
    __table_args__ = (
        tenant_key(),
        reference("uploaded_by", "users"),
        reference("supersedes_id", "documents"),
        UniqueConstraint("tenant_id", "sha256", name=DUPLICATE_FILE_CONSTRAINT),
        CheckConstraint(f"type IN {tuple(kind.value for kind in DocumentType)}", name="type"),
        CheckConstraint(
            "supersedes_id IS NULL OR (type = 'contract' AND supersedes_id <> id)",
            name="supersedes",
        ),
        CheckConstraint(
            "(type = 'purchase_invoice' AND status NOT IN ('indexed','superseded')) OR "
            "(type = 'contract' AND status IN ('uploaded','extracting','indexed','superseded','failed') "
            "AND content_type = 'application/pdf')",
            name="type_status",
        ),
        CheckConstraint("size_bytes > 0", name="size"),
        CheckConstraint("review_revision >= 0", name="revision"),
        CheckConstraint(
            f"status IN {tuple(status.value for status in DocumentStatus)}", name="status"
        ),
        CheckConstraint(
            f"(failure_code IS NULL OR failure_code IN {tuple(code.value for code in FailureCode)})"
            " AND ((status = 'failed') = (failure_code IS NOT NULL))",
            name="failure_code",
        ),
    )

    type: Mapped[str] = mapped_column(Text, server_default="purchase_invoice")
    filename: Mapped[str] = mapped_column(Text)
    content_type: Mapped[str] = mapped_column(Text)
    size_bytes: Mapped[int]
    sha256: Mapped[str] = mapped_column(String(64))
    storage_path: Mapped[str] = mapped_column(Text)
    uploaded_by: Mapped[UUID]
    status: Mapped[str] = mapped_column(Text, server_default="uploaded")
    failure_code: Mapped[str | None] = mapped_column(Text)
    review_revision: Mapped[int] = mapped_column(server_default="0")
    supersedes_id: Mapped[UUID | None]


class DocumentChunk(Owned, Base):
    __tablename__ = "document_chunks"
    __table_args__ = (
        tenant_key(),
        reference("document_id", "documents", ondelete="CASCADE"),
        UniqueConstraint("tenant_id", "document_id", "position"),
        CheckConstraint("page > 0 AND position >= 0", name="position"),
        CheckConstraint(
            "(embedding IS NULL AND embedding_model IS NULL) OR "
            "(embedding_model IS NOT NULL AND cardinality(embedding) = 768 "
            "AND embedding IS NOT NULL)",
            name="embedding",
        ),
    )

    document_id: Mapped[UUID]
    position: Mapped[int]
    page: Mapped[int]
    section: Mapped[str | None] = mapped_column(Text)
    passage: Mapped[str] = mapped_column(Text)
    search_context: Mapped[str] = mapped_column(Text)
    embedding_model: Mapped[str | None] = mapped_column(Text)
    embedding: Mapped[list[float] | None] = mapped_column(ARRAY(Float))


class ExtractionJob(Owned, Updated, Base):
    __tablename__ = "extraction_jobs"
    __table_args__ = (
        tenant_key(),
        reference("document_id", "documents", ondelete="CASCADE"),
        UniqueConstraint("tenant_id", "document_id"),
        CheckConstraint("status IN ('queued','running','succeeded','failed')", name="status"),
        CheckConstraint("attempts >= 0", name="attempts"),
    )

    document_id: Mapped[UUID]
    status: Mapped[str] = mapped_column(Text, server_default="queued")
    model: Mapped[str | None] = mapped_column(Text)
    attempts: Mapped[int] = mapped_column(SmallInteger, server_default="0")
    last_error: Mapped[str | None] = mapped_column(Text)
    latency_ms: Mapped[int | None]
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ExtractedField(Owned, Base):
    __tablename__ = "extracted_fields"
    __table_args__ = (
        tenant_key(),
        reference("job_id", "extraction_jobs", ondelete="CASCADE"),
        CheckConstraint(f"field_name IN {HEADER_FIELDS + ITEM_FIELDS}", name="name"),
        CheckConstraint(f"(field_name IN {HEADER_FIELDS}) = (item_index IS NULL)", name="position"),
        CheckConstraint("item_index >= 0", name="index"),
    )

    job_id: Mapped[UUID]
    field_name: Mapped[str] = mapped_column(Text)
    item_index: Mapped[int | None] = mapped_column(SmallInteger)
    extracted_value: Mapped[str | None] = mapped_column(Text)
    flags: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default="{}")


class ReviewTask(Owned, Updated, Base):
    __tablename__ = "review_tasks"
    __table_args__ = (
        tenant_key(),
        reference("job_id", "extraction_jobs", ondelete="CASCADE"),
        reference("reviewer_id", "users"),
        UniqueConstraint("tenant_id", "job_id"),
        CheckConstraint("status IN ('pending','approved','rejected')", name="status"),
        CheckConstraint("(status = 'pending') = (decided_at IS NULL)", name="decision"),
        CheckConstraint(
            "revision >= 1 AND blocking_count >= 0 AND warning_count >= 0", name="counters"
        ),
    )

    job_id: Mapped[UUID]
    reviewer_id: Mapped[UUID | None]
    status: Mapped[str] = mapped_column(Text, server_default="pending")
    revision: Mapped[int]
    manual_entry: Mapped[bool] = mapped_column(server_default=text("false"))
    working_copy: Mapped[dict] = mapped_column(JSONB)
    corrections: Mapped[list | None] = mapped_column(JSONB(none_as_null=True))
    notes: Mapped[str | None] = mapped_column(Text)
    blocking_count: Mapped[int] = mapped_column(SmallInteger, server_default="0")
    warning_count: Mapped[int] = mapped_column(SmallInteger, server_default="0")
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


Index(
    "ix_documents_tenant_status_created",
    Document.tenant_id,
    Document.status,
    Document.created_at.desc(),
)
Index("ix_documents_tenant_created", Document.tenant_id, Document.created_at.desc())
Index(
    "ux_documents_contract_successor",
    Document.tenant_id,
    Document.supersedes_id,
    unique=True,
    postgresql_where=Document.supersedes_id.is_not(None)
    & Document.status.in_(("indexed", "superseded")),
)
Index(
    "ix_jobs_pending",
    ExtractionJob.status,
    postgresql_where=ExtractionJob.status.in_(("queued", "running")),
)
Index(
    "ux_extracted_fields_key",
    ExtractedField.tenant_id,
    ExtractedField.job_id,
    ExtractedField.field_name,
    func.coalesce(ExtractedField.item_index, -1),
    unique=True,
)
