"""Resolve bearer identities and enforce the V1 permissions before business logic."""

from dataclasses import replace
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.audit import audit
from app.core.contract import Permission
from app.core.errors import Problem
from app.core.tenant import TenantContext
from app.models import User
from app.repositories.base import get

bearer = HTTPBearer(auto_error=False)


def current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> TenantContext:
    if credentials is None:
        raise Problem("UNAUTHENTICATED")
    context = request.app.state.security.read(credentials.credentials, request.state.request_id)
    with request.app.state.database.tenant(context.tenant_id) as session:
        user = get(session, User, context.user_id)
        if user is None or not user.is_active:
            raise Problem("UNAUTHENTICATED")
        # Recheck revocations on every request. New grants require a fresh sign-in.
        return replace(
            context,
            role=user.role,
            permissions=frozenset(
                permission for permission in context.permissions if permission in user.permissions
            ),
        )


def require_permission(permission: Permission):
    def check(
        request: Request, context: Annotated[TenantContext, Depends(current_user)]
    ) -> TenantContext:
        if permission not in context.permissions:
            with request.app.state.database.tenant(context.tenant_id) as session:
                audit(session, "access.denied", context, params={"required_permission": permission})
            raise Problem("FORBIDDEN", [{"required_permission": permission}])
        return context

    return check
