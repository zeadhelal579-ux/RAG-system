"""Authenticate accounts and return the identity enforced by the access token."""

from hashlib import sha256

from sqlalchemy import func, select

from app.api.schemas.auth import LoginRequest, MeOut, SessionOut, TenantOut, UserOut
from app.core.audit import audit
from app.core.contract import Permission
from app.core.errors import Problem
from app.core.security import Security, verify_password
from app.core.tenant import TenantContext
from app.db.session import Database
from app.models import Tenant, User
from app.repositories.base import get


class AuthService:
    def __init__(self, database: Database, security: Security):
        self.database = database
        self.security = security

    def login(self, credentials: LoginRequest, request_id: str) -> SessionOut:
        with self.database.system() as session:
            user = session.scalar(select(User).where(func.lower(User.email) == credentials.email))
            password_hash = (
                user.password_hash if user and user.is_active else self.security.dummy_hash
            )
            matches = verify_password(credentials.password, password_hash)
            if user and user.is_active and matches:
                context = TenantContext(
                    user.tenant_id,
                    user.id,
                    user.role,
                    frozenset(Permission(value) for value in user.permissions),
                    request_id,
                )
                identity = self._identity(user, session.get(Tenant, user.tenant_id), context)
                audit(session, "auth.login", context)
                return SessionOut(
                    **identity.model_dump(),
                    access_token=self.security.issue(context),
                    expires_in=self.security.expires_in,
                )
            email_hash = sha256(credentials.email.encode()).hexdigest()[:16]
            audit(
                session,
                "auth.login_failed",
                request_id=request_id,
                params={"email_hash": email_hash},
            )
        raise Problem("INVALID_CREDENTIALS")

    def me(self, context: TenantContext) -> MeOut:
        with self.database.tenant(context.tenant_id) as session:
            user = get(session, User, context.user_id)
            if not user or not user.is_active:
                raise Problem("UNAUTHENTICATED")
            return self._identity(user, session.get(Tenant, context.tenant_id), context)

    @staticmethod
    def _identity(user: User, tenant: Tenant, context: TenantContext) -> MeOut:
        return MeOut(
            user=UserOut(
                id=user.id,
                email=user.email,
                display_name=user.display_name,
                role=context.role,
                permissions=sorted(context.permissions),
            ),
            tenant=TenantOut(id=tenant.id, name=tenant.name, currency=tenant.currency),
        )
