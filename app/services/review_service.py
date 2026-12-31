"""Manage human review and promote validated invoice snapshots in one transaction."""

from datetime import UTC, datetime
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.schemas.review import (
    ApproveOut,
    ApproveRequest,
    Header,
    MaterialOption,
    RejectRequest,
    ReviewUpdate,
    ReviewView,
    Snapshot,
    SupplierOption,
)
from app.core.audit import audit
from app.core.contract import EDITABLE, DocumentStatus
from app.core.errors import Problem
from app.core.tenant import TenantContext
from app.db.session import Database
from app.models import Document, ExtractedField, ExtractionJob, Material, ReviewTask, Supplier
from app.repositories import catalog, documents, purchase_orders
from app.services import review_view
from app.services.document_service import change_status, conflict
from app.services.review_values import approve_order, normalize_changes


class ReviewService:
    def __init__(self, database: Database, timezone: ZoneInfo):
        self.database = database
        self.timezone = timezone

    def get(self, context: TenantContext, document_id: UUID) -> ReviewView:
        with self.database.tenant(context.tenant_id) as session:
            document = documents.get_document(session, document_id)
            documents.require_invoice(document)
            if document.status in {DocumentStatus.UPLOADED, DocumentStatus.EXTRACTING}:
                raise conflict(document)
            task = documents.get_task(session, document.id)
            snapshot = Snapshot.model_validate(task.working_copy)
            return self._view(session, document, task, snapshot)

    def update(self, context: TenantContext, document_id: UUID, update: ReviewUpdate) -> ReviewView:
        with self.database.tenant(context.tenant_id) as session:
            document, task = self._lock_review(session, document_id, update.expected_revision)
            before = Snapshot.model_validate(task.working_copy)
            snapshot = normalize_changes(session, update, before)
            assessment = self._assess(session, document, snapshot)
            if snapshot != before:
                self._advance_revision(document, task)
                task.working_copy = snapshot.model_dump(mode="json")
                counts = assessment.findings.summary()
                task.blocking_count, task.warning_count = counts.blocking, counts.warnings
                changed = review_view.corrections(snapshot, dict(review_view.iter_fields(before)))
                audit(
                    session,
                    "review.update",
                    context,
                    params={
                        "document_id": str(document.id),
                        "revision": task.revision,
                        "fields": sorted({entry["field_name"] for entry in changed}),
                    },
                )
            return review_view.view(
                document, task, assessment, review_view.original_fields(session, task)
            )

    def approve(
        self, context: TenantContext, document_id: UUID, request: ApproveRequest
    ) -> ApproveOut:
        try:
            with self.database.tenant(context.tenant_id) as session:
                return self._approve(session, context, document_id, request)
        except IntegrityError as exc:
            raise Problem("VALIDATION_FAILED", [{"issue": "database_constraint"}]) from exc

    def _approve(
        self, session: Session, context: TenantContext, document_id: UUID, request: ApproveRequest
    ) -> ApproveOut:
        document, task = self._lock_review(session, document_id, request.expected_revision)
        snapshot = Snapshot.model_validate(task.working_copy)
        supplier = None
        if snapshot.supplier_id:
            supplier = session.scalar(
                select(Supplier).where(Supplier.id == snapshot.supplier_id).with_for_update(),
            )
        assessment = self._assess(session, document, snapshot)
        check_approval(assessment, request.acknowledge)
        if supplier is None:
            supplier = catalog.get_or_create(session, Supplier, name=snapshot.header.supplier_name)
            supplier = session.scalar(
                select(Supplier).where(Supplier.id == supplier.id).with_for_update()
            )
            assigned = snapshot.model_copy(update={"supplier_id": supplier.id})
            check_approval(self._assess(session, document, assigned), request.acknowledge)
        order, resolved = approve_order(session, document, snapshot, supplier)
        task.corrections = review_view.corrections(
            snapshot, review_view.original_fields(session, task)
        )
        task.working_copy = resolved.model_dump(mode="json")
        counts = self._assess(session, document, resolved).findings.summary()
        task.blocking_count, task.warning_count = counts.blocking, counts.warnings
        self._decide(document, task, context.user_id, DocumentStatus.APPROVED)
        audit(
            session,
            "review.approve",
            context,
            params={
                "document_id": str(document.id),
                "purchase_order_id": str(order.id),
                "warning_codes": sorted(set(request.acknowledge)),
            },
        )
        return ApproveOut(
            document=documents.get_document_out(session, document.id),
            purchase_order=purchase_orders.order_output(session, order, supplier),
        )

    def reject(self, context: TenantContext, document_id: UUID, request: RejectRequest):
        with self.database.tenant(context.tenant_id) as session:
            document, task = self._lock_review(session, document_id, request.expected_revision)
            self._decide(document, task, context.user_id, DocumentStatus.REJECTED)
            task.notes = request.reason
            audit(session, "review.reject", context, params={"document_id": str(document.id)})
            return documents.get_document_out(session, document.id)

    def open_review(
        self, session: Session, document: Document, job: ExtractionJob, snapshot: Snapshot | None
    ) -> None:
        manual = snapshot is None
        if manual:
            snapshot = Snapshot(header=Header(), items=[])
        else:
            review_view.resolve_catalog_matches(session, snapshot)
        assessment = self._assess(session, document, snapshot)
        counts = assessment.findings.summary()
        document.review_revision += 1
        session.add(
            ReviewTask(
                tenant_id=document.tenant_id,
                job_id=job.id,
                working_copy=snapshot.model_dump(mode="json"),
                revision=document.review_revision,
                manual_entry=manual,
                blocking_count=counts.blocking,
                warning_count=counts.warnings,
            )
        )
        if not manual:
            session.add_all(
                [
                    ExtractedField(
                        tenant_id=document.tenant_id,
                        job_id=job.id,
                        field_name=key,
                        item_index=index,
                        extracted_value=value,
                        flags=assessment.findings.fields.get((index, key), []),
                    )
                    for (index, key), value in review_view.iter_fields(snapshot)
                ]
            )

    def suppliers(self, context: TenantContext, query: str, limit: int) -> list[SupplierOption]:
        with self.database.tenant(context.tenant_id) as session:
            return [
                SupplierOption(id=item.id, name=item.name, aliases=item.aliases)
                for item in (
                    hit.entity for hit in catalog.search(session, Supplier, query, limit=limit)
                )
            ]

    def materials(self, context: TenantContext, query: str, limit: int) -> list[MaterialOption]:
        with self.database.tenant(context.tenant_id) as session:
            return [
                MaterialOption(id=item.id, name=item.name, unit=item.unit)
                for item in (
                    hit.entity for hit in catalog.search(session, Material, query, limit=limit)
                )
            ]

    def _assess(
        self, session: Session, document: Document, snapshot: Snapshot
    ) -> review_view.Assessment:
        return review_view.assess(session, document, snapshot, datetime.now(self.timezone).date())

    def _view(
        self, session: Session, document: Document, task: ReviewTask, snapshot: Snapshot
    ) -> ReviewView:
        return review_view.view(
            document,
            task,
            self._assess(session, document, snapshot),
            review_view.original_fields(session, task),
        )

    @staticmethod
    def _lock_review(
        session: Session, document_id: UUID, expected_revision: int
    ) -> tuple[Document, ReviewTask]:
        document = documents.get_document(session, document_id, lock=True)
        documents.require_invoice(document)
        if document.status not in EDITABLE or expected_revision != document.review_revision:
            raise conflict(document)
        return document, documents.get_task(session, document_id)

    @staticmethod
    def _advance_revision(document: Document, task: ReviewTask) -> None:
        document.review_revision += 1
        task.revision = document.review_revision

    def _decide(
        self, document: Document, task: ReviewTask, reviewer: UUID, status: DocumentStatus
    ) -> None:
        change_status(document, status)
        self._advance_revision(document, task)
        task.status, task.reviewer_id, task.decided_at = status.value, reviewer, datetime.now(UTC)


def check_approval(assessment: review_view.Assessment, acknowledged: list[str]) -> None:
    failed = [check for check in assessment.findings.summary().checks if not check.ok]
    blocking = [check.code for check in failed if check.severity == "blocking"]
    warnings = [
        check.code
        for check in failed
        if check.severity == "warning" and check.code not in acknowledged
    ]
    if blocking or warnings:
        raise Problem("APPROVAL_BLOCKED", [{"blocking": blocking, "unacknowledged": warnings}])
