"""Read document summaries and lock document rows for state changes."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.schemas.documents import DocumentOut
from app.core.contract import DocumentType
from app.core.errors import Problem
from app.models import Document, ExtractionJob, PurchaseOrder, ReviewTask, User


def document_statement():
    return (
        select(
            Document, User, ReviewTask.blocking_count, ReviewTask.warning_count, PurchaseOrder.id
        )
        .join(User, (User.tenant_id == Document.tenant_id) & (User.id == Document.uploaded_by))
        .outerjoin(
            ExtractionJob,
            (ExtractionJob.tenant_id == Document.tenant_id)
            & (ExtractionJob.document_id == Document.id),
        )
        .outerjoin(
            ReviewTask,
            (ReviewTask.tenant_id == ExtractionJob.tenant_id)
            & (ReviewTask.job_id == ExtractionJob.id),
        )
        .outerjoin(
            PurchaseOrder,
            (PurchaseOrder.tenant_id == Document.tenant_id)
            & (PurchaseOrder.source_document_id == Document.id),
        )
    )


def output(row) -> DocumentOut:
    document, user, blocking, warnings, order_id = row
    return DocumentOut(
        id=document.id,
        type=document.type,
        filename=document.filename,
        status=document.status,
        failure_code=document.failure_code,
        purchase_order_id=order_id,
        flags_summary=None if blocking is None else {"blocking": blocking, "warnings": warnings},
        uploaded_by={"id": user.id, "display_name": user.display_name},
        created_at=document.created_at,
        updated_at=document.updated_at,
    )


def get_document_out(session: Session, document_id: UUID) -> DocumentOut:
    row = session.execute(document_statement().where(Document.id == document_id)).one_or_none()
    if row is None:
        raise Problem("NOT_FOUND")
    return output(row)


def get_document(session: Session, document_id: UUID, *, lock: bool = False) -> Document:
    statement = select(Document).where(Document.id == document_id)
    if lock:
        statement = statement.with_for_update()
    document = session.scalar(statement)
    if document is None:
        raise Problem("NOT_FOUND")
    return document


def get_job(session: Session, document_id: UUID) -> ExtractionJob:
    return session.scalars(
        select(ExtractionJob).where(ExtractionJob.document_id == document_id)
    ).one()


def require_invoice(document: Document) -> None:
    if document.type != DocumentType.PURCHASE_INVOICE:
        raise Problem("NOT_FOUND")


def get_task(session: Session, document_id: UUID) -> ReviewTask:
    statement = (
        select(ReviewTask)
        .join(
            ExtractionJob,
            (ExtractionJob.tenant_id == ReviewTask.tenant_id)
            & (ExtractionJob.id == ReviewTask.job_id),
        )
        .where(ExtractionJob.document_id == document_id)
    )
    return session.scalars(statement).one()
