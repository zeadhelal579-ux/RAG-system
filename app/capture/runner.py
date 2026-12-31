"""Claim persisted extraction jobs, recover interrupted runs, and open one review per job."""

import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from threading import BoundedSemaphore, Lock
from time import monotonic, sleep
from uuid import UUID

import anyio
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.capture.pipeline import Extraction, InvalidExtraction, InvoicePipeline
from app.core.audit import audit
from app.core.contract import DocumentStatus, DocumentType, FailureCode
from app.core.tenant import TenantContext
from app.db.session import Database
from app.llm.client import LlmUnavailable
from app.models import Document, DocumentChunk, ExtractionJob
from app.rag.indexing import ContractIndex, ContractIndexer, NoSearchableText, passage_context
from app.repositories import documents
from app.repositories.base import get
from app.services.document_service import change_status
from app.services.review_service import ReviewService
from app.services.storage import FileStorage

LOG = logging.getLogger("bayan.extraction")


@dataclass(frozen=True)
class Work:
    tenant_id: UUID
    job_id: UUID
    request_id: str


@dataclass(frozen=True)
class Original:
    document_id: UUID
    mime_type: str
    storage_key: str
    kind: str
    filename: str


class ExtractionRunner:
    def __init__(
        self,
        database: Database,
        storage: FileStorage,
        review: ReviewService,
        pipeline: InvoicePipeline,
        max_attempts: int,
        indexer: ContractIndexer | None = None,
    ):
        self.database = database
        self.storage = storage
        self.review = review
        self.pipeline = pipeline
        self.indexer = indexer or ContractIndexer(None)
        self.max_attempts = max_attempts
        self.slots = BoundedSemaphore(2)
        self.active: set[UUID] = set()
        self.active_lock = Lock()
        self.web_slots = anyio.CapacityLimiter(2)

    async def run_background(self, work: Work) -> None:
        await anyio.to_thread.run_sync(self.run_job, work, limiter=self.web_slots)

    def recover_pending_jobs(self) -> None:
        with self.database.system() as session:
            pending = session.execute(
                select(ExtractionJob.tenant_id, ExtractionJob.id)
                .where(ExtractionJob.status.in_(("queued", "running")))
                .order_by(ExtractionJob.created_at),
            ).all()
        for tenant_id, job_id in pending:
            self.run_job(Work(tenant_id, job_id, f"recovery-{job_id}"), resume=True)

    def run_job(self, work: Work, *, resume: bool = False) -> None:
        with self.active_lock:
            if work.job_id in self.active:
                return
            self.active.add(work.job_id)
        try:
            with self.slots:
                original = self._claim(work, resume=resume)
                if original:
                    self._process(work, original)
        except Exception as exc:
            LOG.error(
                "extraction_job_failed request_id=%s job_id=%s type=%s",
                work.request_id,
                work.job_id,
                type(exc).__name__,
            )
        finally:
            with self.active_lock:
                self.active.remove(work.job_id)

    def _claim(self, work: Work, *, resume: bool) -> Original | None:
        with self.database.tenant(work.tenant_id) as session:
            job = get(session, ExtractionJob, work.job_id)
            if not job:
                return None
            document = documents.get_document(session, job.document_id, lock=True)
            session.refresh(job)
            if job.status == "queued" and document.status == DocumentStatus.UPLOADED:
                change_status(document, DocumentStatus.EXTRACTING)
                job.status = "running"
                job.started_at = datetime.now(UTC)
            elif not (
                resume and job.status == "running" and document.status == DocumentStatus.EXTRACTING
            ):
                return None
            return Original(
                document.id,
                document.content_type,
                document.storage_path,
                document.type,
                document.filename,
            )

    def _process(self, work: Work, original: Original) -> None:
        started = monotonic()
        try:
            data = self.storage.read(original.storage_key)
        except (OSError, ValueError):
            self._finish(work, original, None, FailureCode.INTERNAL_ERROR, started)
            return
        failure = FailureCode.INTERNAL_ERROR
        while attempt := self._record_attempt(work, failure):
            try:
                extraction = (
                    self.indexer.build(data, original.filename)
                    if original.kind == DocumentType.CONTRACT
                    else self.pipeline.extract(data, original.mime_type)
                )
            except NoSearchableText:
                failure = FailureCode.NO_SEARCHABLE_TEXT
                break
            except InvalidExtraction:
                failure = FailureCode.INVALID_MODEL_OUTPUT
            except LlmUnavailable as exc:
                failure = FailureCode.LLM_UNAVAILABLE
                if exc.unconfigured:
                    break
            except Exception as exc:
                LOG.error(
                    "extraction_provider_failed job_id=%s type=%s", work.job_id, type(exc).__name__
                )
                break
            else:
                self._finish(work, original, extraction, None, started)
                return
            if attempt < self.max_attempts:
                sleep(min(0.5 * 2 ** (attempt - 1), 3))
        self._finish(work, original, None, failure, started)

    def _record_attempt(self, work: Work, failure: FailureCode) -> int:
        with self.database.tenant(work.tenant_id) as session:
            job = get(session, ExtractionJob, work.job_id)
            if job.attempts:
                job.last_error = failure
            if job.attempts >= self.max_attempts:
                return 0
            job.attempts += 1
            return job.attempts

    def _finish(
        self,
        work: Work,
        original: Original,
        extraction: Extraction | ContractIndex | None,
        failure: FailureCode | None,
        started: float,
    ) -> None:
        with self.database.tenant(work.tenant_id) as session:
            document = documents.get_document(session, original.document_id, lock=True)
            job = get(session, ExtractionJob, work.job_id)
            if job.status != "running" or document.status != DocumentStatus.EXTRACTING:
                return
            contract = document.type == DocumentType.CONTRACT
            invoice = extraction if isinstance(extraction, Extraction) else None
            index = extraction if isinstance(extraction, ContractIndex) else None
            if contract:
                if index:
                    failure = self._publish_index(session, document, index)
                success_status = DocumentStatus.INDEXED
            else:
                self.review.open_review(
                    session, document, job, invoice.snapshot if invoice else None
                )
                success_status = DocumentStatus.NEEDS_REVIEW
            change_status(document, DocumentStatus.FAILED if failure else success_status, failure)
            job.status = "failed" if failure else "succeeded"
            job.finished_at = datetime.now(UTC)
            job.latency_ms = int((monotonic() - started) * 1000)
            job.last_error = failure
            usage = invoice.usage if invoice else None
            job.model = (
                usage.model if usage else index.embedding_model if index and not failure else None
            )
            audit(
                session,
                "contract.index" if contract else "extraction.run",
                TenantContext(
                    work.tenant_id, document.uploaded_by, "", frozenset(), work.request_id
                ),
                params={
                    "document_id": str(document.id),
                    "job_id": str(job.id),
                    "attempts": job.attempts,
                },
                result_summary=failure or "succeeded",
                latency_ms=job.latency_ms,
                model=job.model,
                tokens_in=usage.tokens_in if usage else None,
                tokens_out=usage.tokens_out if usage else None,
            )

    @staticmethod
    def _publish_index(
        session: Session, document: Document, index: ContractIndex
    ) -> FailureCode | None:
        if document.supersedes_id:
            previous = documents.get_document(session, document.supersedes_id, lock=True)
            if previous.status != DocumentStatus.INDEXED:
                return FailureCode.CONTRACT_VERSION_CONFLICT
            change_status(previous, DocumentStatus.SUPERSEDED)
        session.add_all(
            DocumentChunk(
                tenant_id=document.tenant_id,
                document_id=document.id,
                position=position,
                page=passage.page,
                section=passage.section,
                passage=passage.text,
                search_context=passage_context(document.filename, index.reference, passage.section),
                embedding_model=index.embedding_model,
                embedding=index.embeddings[position] if index.embeddings else None,
            )
            for position, passage in enumerate(index.passages)
        )
        return None
