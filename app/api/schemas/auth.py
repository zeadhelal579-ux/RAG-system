"""Define the login and authenticated identity contracts."""

import re
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.api.schemas.common import Input, Nonblank
from app.core.contract import Permission

EMAIL = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")


class LoginRequest(Input):
    email: Nonblank = Field(max_length=254)
    password: str = Field(min_length=1, max_length=1024)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        if not EMAIL.fullmatch(value):
            raise ValueError("Invalid email")
        return value.lower()


class UserOut(BaseModel):
    id: UUID
    email: str
    display_name: str
    role: Literal["manager", "reviewer", "approver", "limited"]
    permissions: list[Permission]


class TenantOut(BaseModel):
    id: UUID
    name: str
    currency: Literal["EGP"]


class MeOut(BaseModel):
    user: UserOut
    tenant: TenantOut


class SessionOut(MeOut):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
