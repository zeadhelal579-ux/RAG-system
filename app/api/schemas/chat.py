"""Define conversation payloads, confirmations, and grounded source snapshots."""

from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.api.schemas.common import Input, Nonblank, Timestamp


class Selection(Input):
    kind: Literal["supplier", "material"]
    id: UUID


class ChatRequest(Input):
    message: Nonblank = Field(max_length=2000)
    conversation_id: UUID | None = None
    selection: Selection | None = None


class Candidate(BaseModel):
    id: UUID
    label: str
    hint: str | None = None


class Clarification(BaseModel):
    kind: Literal["supplier", "material"]
    question: str
    options: list[Candidate]


class Source(BaseModel):
    type: Literal["purchase_order", "supplier_summary", "price_history", "document"]
    id: UUID
    ref: str
    document_id: UUID | None = None
    snapshot: dict[str, Any]


class MessageOut(BaseModel):
    id: UUID
    role: Literal["user", "assistant"]
    content: str
    sources: list[Source]
    clarification: Clarification | None
    created_at: Timestamp


class ConversationSummary(BaseModel):
    id: UUID
    title: str
    updated_at: Timestamp


class ConversationDetail(BaseModel):
    id: UUID
    title: str
    messages: list[MessageOut]
