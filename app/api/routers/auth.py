"""Expose login and session restoration over the shared bearer contract."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response

from app.api.deps import current_user
from app.api.schemas.auth import LoginRequest, MeOut, SessionOut
from app.core.tenant import TenantContext

router = APIRouter(tags=["auth"])


@router.post("/auth/login", response_model=SessionOut, operation_id="API-01")
def login(request: Request, response: Response, credentials: LoginRequest) -> SessionOut:
    request.app.state.rate_limit.check(
        "login", request.client.host if request.client else "unknown"
    )
    response.headers["Cache-Control"] = "no-store"
    return request.app.state.auth.login(credentials, request.state.request_id)


@router.get("/auth/me", response_model=MeOut, operation_id="API-02")
def me(request: Request, context: Annotated[TenantContext, Depends(current_user)]) -> MeOut:
    return request.app.state.auth.me(context)
