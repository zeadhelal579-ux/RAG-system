"""Hash credentials and validate signed bearer-token claims."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from jwt import ExpiredSignatureError, InvalidTokenError

from app.core.contract import ROLE_PRESETS, Permission
from app.core.errors import Problem
from app.core.tenant import TenantContext

PASSWORDS = PasswordHasher()


class Security:
    def __init__(self, secret: str, expires_minutes: int):
        self.secret = secret
        self.expires_in = expires_minutes * 60
        self.dummy_hash = PASSWORDS.hash(str(uuid4()))

    def issue(self, context: TenantContext) -> str:
        now = datetime.now(UTC)
        return jwt.encode(
            {
                "sub": str(context.user_id),
                "tenant_id": str(context.tenant_id),
                "role": context.role,
                "permissions": sorted(context.permissions),
                "iat": now,
                "exp": now + timedelta(seconds=self.expires_in),
            },
            self.secret,
            algorithm="HS256",
        )

    def read(self, token: str, request_id: str) -> TenantContext:
        try:
            claims = jwt.decode(
                token,
                self.secret,
                algorithms=["HS256"],
                options={
                    "require": ["sub", "tenant_id", "role", "permissions", "iat", "exp"],
                },
            )
            if claims["role"] not in ROLE_PRESETS or not isinstance(claims["permissions"], list):
                raise ValueError("Invalid claims")
            return TenantContext(
                UUID(claims["tenant_id"]),
                UUID(claims["sub"]),
                claims["role"],
                frozenset(Permission(value) for value in claims["permissions"]),
                request_id,
            )
        except ExpiredSignatureError as exc:
            raise Problem("TOKEN_EXPIRED") from exc
        except (InvalidTokenError, ValueError, TypeError, AttributeError) as exc:
            raise Problem("UNAUTHENTICATED") from exc


def verify_password(candidate: str, password_hash: str) -> bool:
    try:
        return PASSWORDS.verify(password_hash, candidate)
    except (VerifyMismatchError, InvalidHashError):
        return False
