"""Expose invoice and contract upload, polling, retrieval, and reprocessing."""

import re
from typing import Annotated
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, Form, Query, Request, Response, UploadFile

from app.api.deps import require_permission
from app.api.schemas.common import Page
from app.api.schemas.documents import DocumentOut
from app.capture.runner import Work
from app.core.contract import DocumentType, Permission
from app.core.tenant import TenantContext
from app.services.document_service import DocumentFilters, DocumentUpload

router = APIRouter(tags=["documents"])
Uploader = Annotated[TenantContext, Depends(require_permission(Permission.UPLOAD))]
Viewer = Annotated[TenantContext, Depends(require_permission(Permission.VIEW))]
CONTROL = re.compile(r"[\x00-\x1f\x7f]")


@router.post("/documents", response_model=DocumentOut, status_code=202, operation_id="API-07")
def upload(
    request: Request,
    tasks: BackgroundTasks,
    context: Uploader,
    file: UploadFile,
    document_type: Annotated[DocumentType, Form()] = DocumentType.PURCHASE_INVOICE,
    supersedes_id: Annotated[UUID | None, Form()] = None,
) -> DocumentOut:
    request.app.state.rate_limit.check("upload", str(context.user_id))
    original_name = (file.filename or "").replace("\\", "/").rsplit("/", 1)[-1]
    filename = CONTROL.sub("", original_name).strip()[:255] or document_type.value
    pending = request.app.state.documents.upload(
        context, DocumentUpload(filename, file.file, document_type, supersedes_id)
    )
    tasks.add_task(
        request.app.state.runner.run_background,
        Work(context.tenant_id, pending.job_id, context.request_id),
    )
    return pending.document


@router.get("/documents", response_model=Page[DocumentOut], operation_id="API-08")
def list_documents(
    request: Request, context: Viewer, filters: Annotated[DocumentFilters, Query()]
) -> Page[DocumentOut]:
    return request.app.state.documents.list(context, filters)


@router.get("/documents/{document_id}", response_model=DocumentOut, operation_id="API-09")
def document(request: Request, context: Viewer, document_id: UUID) -> DocumentOut:
    return request.app.state.documents.get(context, document_id)


@router.get(
    "/documents/{document_id}/file",
    response_class=Response,
    operation_id="API-10",
    responses={
        200: {
            "content": {
                kind: {"schema": {"type": "string", "format": "binary"}}
                for kind in ("application/pdf", "image/png", "image/jpeg")
            }
        }
    },
)
def original(request: Request, context: Viewer, document_id: UUID) -> Response:
    file = request.app.state.documents.open_file(context, document_id)
    return Response(
        file.data,
        media_type=file.content_type,
        headers={
            "Content-Disposition": f"inline; filename*=UTF-8''{quote(file.filename, safe='')}",
        },
    )


@router.post(
    "/documents/{document_id}/reprocess",
    response_model=DocumentOut,
    status_code=202,
    operation_id="API-11",
)
def reprocess(
    request: Request, tasks: BackgroundTasks, context: Uploader, document_id: UUID
) -> DocumentOut:
    request.app.state.rate_limit.check("upload", str(context.user_id))
    pending = request.app.state.documents.reprocess(context, document_id)
    tasks.add_task(
        request.app.state.runner.run_background,
        Work(context.tenant_id, pending.job_id, context.request_id),
    )
    return pending.document
