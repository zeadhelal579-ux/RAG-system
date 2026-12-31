"""Expose the review snapshot, revision updates, and decision endpoints."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request

from app.api.deps import require_permission
from app.api.schemas.documents import DocumentOut
from app.api.schemas.review import (
    ApproveOut,
    ApproveRequest,
    RejectRequest,
    ReviewUpdate,
    ReviewView,
)
from app.core.contract import Permission
from app.core.tenant import TenantContext

router = APIRouter(tags=["review"])
Reviewer = Annotated[TenantContext, Depends(require_permission(Permission.REVIEW))]


@router.get("/review/{document_id}", response_model=ReviewView, operation_id="API-12")
def get_review(request: Request, context: Reviewer, document_id: UUID) -> ReviewView:
    return request.app.state.review.get(context, document_id)


@router.put("/review/{document_id}/fields", response_model=ReviewView, operation_id="API-13")
def update(
    request: Request, context: Reviewer, document_id: UUID, update: ReviewUpdate
) -> ReviewView:
    return request.app.state.review.update(context, document_id, update)


@router.post("/review/{document_id}/approve", response_model=ApproveOut, operation_id="API-14")
def approve(
    request: Request, context: Reviewer, document_id: UUID, decision: ApproveRequest
) -> ApproveOut:
    return request.app.state.review.approve(context, document_id, decision)


@router.post("/review/{document_id}/reject", response_model=DocumentOut, operation_id="API-15")
def reject(
    request: Request, context: Reviewer, document_id: UUID, decision: RejectRequest
) -> DocumentOut:
    return request.app.state.review.reject(context, document_id, decision)
