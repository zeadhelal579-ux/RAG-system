"""Compose the Bayan API, infrastructure adapters, recovery, and transport boundaries."""

import logging
from contextlib import asynccontextmanager
from zoneinfo import ZoneInfo

import anyio
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException

from app.api.routers import auth, chat, documents, lookups, review
from app.capture.pipeline import InvoicePipeline
from app.capture.runner import ExtractionRunner
from app.core.config import Settings
from app.core.errors import Problem
from app.core.logging import configure_logging
from app.core.middleware import SECURITY_HEADERS, BodyLimitMiddleware, RequestMiddleware
from app.core.rate_limit import RateLimiter
from app.core.security import Security
from app.db.session import Database
from app.llm.client import DocumentEmbedder, LlmClient
from app.llm.gemini_client import GeminiClient
from app.llm.orchestrator import Orchestrator
from app.rag.indexing import ContractIndexer
from app.rag.search import ContractSearch
from app.services.auth_service import AuthService
from app.services.conversation_service import ConversationService
from app.services.document_service import DocumentService
from app.services.review_service import ReviewService
from app.services.storage import LocalFileStorage
from app.tools.registry import Registry

LOG = logging.getLogger("bayan")


def create_app(
    settings: Settings | None = None,
    client: LlmClient | None = None,
    *,
    embedder: DocumentEmbedder | None = None,
) -> FastAPI:
    settings = settings or Settings()
    configure_logging(settings.log_level)
    database = Database(settings.database_url.get_secret_value())
    storage = LocalFileStorage(settings.storage_root)
    security = Security(settings.jwt_secret.get_secret_value(), settings.jwt_expires_minutes)
    timezone = ZoneInfo(settings.app_timezone)
    if client is None:
        gemini = GeminiClient(settings)
        client = gemini
        if embedder is None and gemini.key and gemini.embedding_model:
            embedder = gemini
    registry = Registry(
        database, timezone, settings.tool_max_rows, ContractSearch(database, embedder)
    )
    review_service = ReviewService(database, timezone)
    conversation_service = ConversationService(database, settings.chat_history_messages)
    runner = ExtractionRunner(
        database,
        storage,
        review_service,
        InvoicePipeline(client),
        settings.extraction_max_attempts,
        ContractIndexer(embedder),
    )

    @asynccontextmanager
    async def lifespan(_app):
        await anyio.to_thread.run_sync(storage.ensure_ready)
        try:
            async with anyio.create_task_group() as tasks:
                tasks.start_soon(recover_jobs, runner)
                yield
                tasks.cancel_scope.cancel()
        finally:
            await anyio.to_thread.run_sync(client.close)
            await anyio.to_thread.run_sync(database.engine.dispose)

    api = FastAPI(
        title="Bayan Business Platform",
        version="2.0.0",
        lifespan=lifespan,
        openapi_url="/openapi.json" if settings.api_docs_enabled else None,
    )
    api.state.database, api.state.security = database, security
    api.state.rate_limit = RateLimiter(settings.rate_limit_enabled)
    api.state.auth = AuthService(database, security)
    api.state.documents = DocumentService(
        database, storage, (settings.upload_max_mb, settings.upload_allowed_types)
    )
    api.state.review, api.state.runner = review_service, runner
    api.state.conversations = conversation_service
    api.state.orchestrator = Orchestrator(
        client, registry, conversation_service, settings.llm_max_tool_steps
    )
    for router in (auth.router, chat.router, documents.router, review.router, lookups.router):
        api.include_router(router)

    @api.get("/health", tags=["operations"], operation_id="API-03")
    async def health() -> dict[str, str]:
        try:
            with anyio.fail_after(2):
                await anyio.to_thread.run_sync(probe, database, abandon_on_cancel=True)
        except (SQLAlchemyError, TimeoutError):
            return {"status": "ok", "db": "down"}
        return {"status": "ok", "db": "ok"}

    api.add_exception_handler(Problem, handle_problem)
    api.add_exception_handler(RequestValidationError, handle_validation)
    api.add_exception_handler(HTTPException, handle_http)
    api.add_exception_handler(Exception, handle_unexpected)
    api.add_middleware(BodyLimitMiddleware, upload_max_mb=settings.upload_max_mb)
    api.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PUT"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID", "Retry-After"],
    )
    api.add_middleware(RequestMiddleware)
    return api


def probe(database: Database) -> None:
    with database.engine.connect() as connection:
        connection.execute(text("SELECT 1"))


async def recover_jobs(runner: ExtractionRunner) -> None:
    while True:
        try:
            await anyio.to_thread.run_sync(runner.recover_pending_jobs)
        except SQLAlchemyError:
            LOG.warning("extraction_recovery_waiting_for_database")
            await anyio.sleep(5)
        else:
            await anyio.sleep(15)


async def handle_problem(request: Request, problem: Problem) -> JSONResponse:
    headers = {"X-Request-ID": request.state.request_id}
    if problem.status == 401:
        headers["WWW-Authenticate"] = "Bearer"
        headers["Cache-Control"] = "no-store"
    if problem.retry_after:
        headers["Retry-After"] = str(problem.retry_after)
    return JSONResponse(
        problem.envelope(request.state.request_id), status_code=problem.status, headers=headers
    )


async def handle_validation(request: Request, error: RequestValidationError) -> JSONResponse:
    details = []
    for entry in error.errors():
        field = ".".join(str(part) for part in entry["loc"][1:]) or "body"
        issue = (
            "too_many_items" if field == "items" and entry["type"] == "too_long" else entry["type"]
        )
        details.append({"field": field, "issue": issue})
    return await handle_problem(request, Problem("VALIDATION_FAILED", details))


async def handle_http(request: Request, error: HTTPException) -> JSONResponse:
    code = {
        400: "VALIDATION_FAILED",
        401: "UNAUTHENTICATED",
        403: "FORBIDDEN",
        404: "NOT_FOUND",
        405: "NOT_FOUND",
        413: "FILE_TOO_LARGE",
        415: "UNSUPPORTED_FILE_TYPE",
    }.get(error.status_code, "INTERNAL_ERROR")
    details = (
        [error.detail] if error.status_code == 413 and isinstance(error.detail, dict) else None
    )
    result = await handle_problem(request, Problem(code, details))
    if error.status_code == 405:
        result.status_code = 405
        if error.headers and "Allow" in error.headers:
            result.headers["Allow"] = error.headers["Allow"]
    return result


async def handle_unexpected(request: Request, error: Exception) -> JSONResponse:
    LOG.error(
        "request_failed request_id=%s type=%s", request.state.request_id, type(error).__name__
    )
    response = await handle_problem(request, Problem("INTERNAL_ERROR"))
    response.headers.update(SECURITY_HEADERS)
    return response
