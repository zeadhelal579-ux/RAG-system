"""Validate uploads and own document state transitions outside human review."""

import logging
from dataclasses import dataclass
from hashlib import sha256
from typing import BinaryIO, Literal
from uuid import UUID, uuid4

from sqlalchemy import delete, select
from sqlalchemy.exc import DBAPIError, IntegrityError, SQLAlchemyError

from app.api.schemas.common import Page, Pagination
from app.api.schemas.documents import DocumentOut
from app.core.audit import audit
from app.core.contract import DOCUMENT_TRANSITIONS, DocumentStatus, DocumentType, FailureCode
from app.core.errors import Problem
from app.core.tenant import TenantContext
from app.db.session import Database
from app.models import Document, ExtractedField, ExtractionJob, ReviewTask
from app.models.documents import DUPLICATE_FILE_CONSTRAINT
from app.repositories import documents
from app.repositories.base import page_rows
from app.services.storage import FileStorage

LOG = logging.getLogger("bayan.documents")
CHUNK_BYTES = 64 * 1024
SIGNATURES = (
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"%PDF-", "application/pdf"),
)


@dataclass(frozen=True)
class PendingDocument:
    document: DocumentOut
    job_id: UUID


@dataclass(frozen=True)
class InvoiceFile:
    filename: str
    content_type: str
    data: bytes


@dataclass(frozen=True)
class DocumentUpload:
    filename: str
    stream: BinaryIO
    kind: DocumentType = DocumentType.PURCHASE_INVOICE
    supersedes_id: UUID | None = None


class DocumentFilters(Pagination):
    status: DocumentStatus | None = None
    type: DocumentType | None = None
    sort: Literal["created_at", "-created_at"] = "-created_at"


class DocumentService:
    def __init__(self, database: Database, storage: FileStorage, limits: tuple[int, list[str]]):
        self.database = database
        self.storage = storage
        self.max_mb, self.allowed_types = limits

    def upload(
        self, context: TenantContext, payload: DocumentUpload | tuple[str, BinaryIO]
    ) -> PendingDocument:
        if isinstance(payload, tuple):
            payload = DocumentUpload(*payload)
        if payload.supersedes_id and payload.kind != DocumentType.CONTRACT:
            raise Problem("VALIDATION_FAILED", [{"field": "supersedes_id"}])
        data, digest, mime = self._read_upload(payload.stream)
        if payload.kind == DocumentType.CONTRACT and mime != "application/pdf":
            raise Problem("UNSUPPORTED_FILE_TYPE", [{"allowed": ["application/pdf"]}])
        document_id = uuid4()
        key = self.storage.save(context.tenant_id, document_id, mime, data)
        try:
            with self.database.tenant(context.tenant_id) as session:
                if payload.supersedes_id:
                    previous = documents.get_document(session, payload.supersedes_id, lock=True)
                    if previous.type != DocumentType.CONTRACT:
                        raise Problem("NOT_FOUND")
                    if previous.status != DocumentStatus.INDEXED:
                        raise conflict(previous)
                document = Document(
                    id=document_id,
                    tenant_id=context.tenant_id,
                    uploaded_by=context.user_id,
                    type=payload.kind,
                    filename=payload.filename,
                    content_type=mime,
                    size_bytes=len(data),
                    sha256=digest,
                    storage_path=key,
                    supersedes_id=payload.supersedes_id,
                )
                session.add(document)
                session.flush()
                job = ExtractionJob(tenant_id=context.tenant_id, document_id=document.id)
                session.add(job)
                audit(session, "document.upload", context, params={"document_id": str(document.id)})
                session.flush()
                return PendingDocument(documents.get_document_out(session, document.id), job.id)
        except IntegrityError as exc:
            self._discard(context, document_id, key)
            if getattr(exc.orig.diag, "constraint_name", None) == DUPLICATE_FILE_CONSTRAINT:
                with self.database.tenant(context.tenant_id) as session:
                    existing = session.scalar(select(Document.id).where(Document.sha256 == digest))
                if existing:
                    raise Problem(
                        "DUPLICATE_DOCUMENT", [{"existing_document_id": str(existing)}]
                    ) from exc
            raise
        except DBAPIError:
            recovered = self._confirm_upload(context, document_id, key)
            if recovered:
                return recovered
            raise
        except Exception:
            self._discard(context, document_id, key)
            raise

    def _confirm_upload(
        self, context: TenantContext, document_id: UUID, key: str
    ) -> PendingDocument | None:
        # A dropped connection during commit can leave the transaction durable.
        try:
            with self.database.tenant(context.tenant_id) as session:
                persisted = session.scalar(select(Document.id).where(Document.id == document_id))
                if persisted:
                    job = documents.get_job(session, document_id)
                    return PendingDocument(documents.get_document_out(session, document_id), job.id)
        except SQLAlchemyError:
            LOG.warning(
                "upload_outcome_unknown request_id=%s document_id=%s",
                context.request_id,
                document_id,
            )
            return None
        self._discard(context, document_id, key)
        return None

    def _discard(self, context: TenantContext, document_id: UUID, key: str) -> None:
        try:
            self.storage.delete(key)
        except OSError:
            LOG.error(
                "upload_cleanup_failed request_id=%s document_id=%s",
                context.request_id,
                document_id,
            )

    def list(self, context: TenantContext, filters: DocumentFilters) -> Page[DocumentOut]:
        with self.database.tenant(context.tenant_id) as session:
            statement = documents.document_statement().where(
                Document.tenant_id == context.tenant_id
            )
            if filters.status:
                statement = statement.where(Document.status == filters.status)
            if filters.type:
                statement = statement.where(Document.type == filters.type)
            descending = filters.sort.startswith("-")
            order = (
                (Document.created_at.desc(), Document.id.desc())
                if descending
                else (Document.created_at, Document.id)
            )
            rows, total = page_rows(session, statement, filters, order)
            return Page[DocumentOut](
                items=[documents.output(row) for row in rows],
                page=filters.page,
                page_size=filters.page_size,
                total=total,
            )

    def get(self, context: TenantContext, document_id: UUID) -> DocumentOut:
        with self.database.tenant(context.tenant_id) as session:
            return documents.get_document_out(session, document_id)

    def open_file(self, context: TenantContext, document_id: UUID) -> InvoiceFile:
        with self.database.tenant(context.tenant_id) as session:
            document = documents.get_document(session, document_id)
            try:
                data = self.storage.read(document.storage_path)
            except (OSError, ValueError) as exc:
                LOG.warning(
                    "original_unavailable request_id=%s document_id=%s",
                    context.request_id,
                    document_id,
                )
                raise Problem("NOT_FOUND") from exc
            audit(session, "document.file_view", context, params={"document_id": str(document_id)})
            return InvoiceFile(document.filename, document.content_type, data)

    def reprocess(self, context: TenantContext, document_id: UUID) -> PendingDocument:
        with self.database.tenant(context.tenant_id) as session:
            document = documents.get_document(session, document_id, lock=True)
            change_status(document, DocumentStatus.UPLOADED)
            job = documents.get_job(session, document.id)
            session.execute(delete(ReviewTask).where(ReviewTask.job_id == job.id))
            session.execute(delete(ExtractedField).where(ExtractedField.job_id == job.id))
            job.status, job.attempts = "queued", 0
            job.started_at = job.finished_at = job.last_error = job.model = job.latency_ms = None
            audit(session, "document.reprocess", context, params={"document_id": str(document_id)})
            return PendingDocument(documents.get_document_out(session, document.id), job.id)

    def _read_upload(self, stream: BinaryIO) -> tuple[bytes, str, str]:
        digest = sha256()
        buffer = bytearray()
        while chunk := stream.read(CHUNK_BYTES):
            if len(buffer) + len(chunk) > self.max_mb * 1024 * 1024:
                raise Problem("FILE_TOO_LARGE", [{"max_mb": self.max_mb}])
            buffer.extend(chunk)
            digest.update(chunk)
        mime = next((mime for prefix, mime in SIGNATURES if buffer.startswith(prefix)), None)
        if mime is None or mime not in self.allowed_types:
            raise Problem("UNSUPPORTED_FILE_TYPE", [{"detected_type": mime}])
        return bytes(buffer), digest.hexdigest(), mime


def change_status(
    document: Document, status: DocumentStatus, failure: FailureCode | None = None
) -> None:
    if status not in DOCUMENT_TRANSITIONS.get(document.status, set()):
        raise conflict(document)
    document.status = status
    document.failure_code = failure


def conflict(document: Document) -> Problem:
    return Problem(
        "STATE_CONFLICT",
        [
            {
                "current_status": document.status,
                "current_revision": document.review_revision,
            }
        ],
    )
