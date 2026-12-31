"""Expose tenant-scoped supplier and material pickers to reviewers."""

from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.api.routers.review import Reviewer
from app.api.schemas.common import Nonblank
from app.api.schemas.review import MaterialOption, SupplierOption

router = APIRouter(tags=["review"])
LookupQuery = Annotated[Nonblank, Query(max_length=80)]
LookupLimit = Annotated[int, Query(ge=1, le=20)]


@router.get("/suppliers", response_model=dict[str, list[SupplierOption]], operation_id="API-16")
def suppliers(request: Request, context: Reviewer, q: LookupQuery, limit: LookupLimit = 10):
    return {"items": request.app.state.review.suppliers(context, q, limit)}


@router.get("/materials", response_model=dict[str, list[MaterialOption]], operation_id="API-17")
def materials(request: Request, context: Reviewer, q: LookupQuery, limit: LookupLimit = 10):
    return {"items": request.app.state.review.materials(context, q, limit)}
