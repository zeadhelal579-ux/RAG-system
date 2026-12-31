"""Persist user-owned turns, history, and verified clarification choices."""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.schemas.chat import (
    ChatRequest,
    Clarification,
    ConversationDetail,
    ConversationSummary,
    MessageOut,
    Selection,
    Source,
)
from app.api.schemas.common import Page, Pagination
from app.core.audit import audit
from app.core.contract import Permission
from app.core.errors import Problem
from app.core.tenant import TenantContext
from app.db.session import Database
from app.models import Conversation, Material, Message, Supplier
from app.repositories.base import get, page_rows

REDACTED_CONTRACT_REPLY = "عرض محتوى العقد يتطلب صلاحية الاطلاع على المستندات."


class ConversationFilters(Pagination):
    sort: Literal["updated_at", "-updated_at"] = "-updated_at"


@dataclass(frozen=True)
class ChatTurn:
    conversation_id: UUID
    user_message_id: UUID
    history: list[tuple[str, str]]
    selection: Selection | None


@dataclass(frozen=True)
class Answer:
    content: str
    sources: list[Source]
    clarification: Clarification | None = None


class ConversationService:
    def __init__(self, database: Database, history_limit: int):
        self.database = database
        self.history_limit = history_limit

    def prepare_turn(self, context: TenantContext, request: ChatRequest) -> ChatTurn:
        with self.database.tenant(context.tenant_id) as session:
            if request.conversation_id:
                conversation = self._owned(session, context, request.conversation_id, lock=True)
            else:
                if request.selection:
                    raise Problem("NOT_FOUND")
                conversation = Conversation(
                    tenant_id=context.tenant_id,
                    user_id=context.user_id,
                    title=request.message[:60],
                )
                session.add(conversation)
                session.flush()
            descending = message_query(conversation.id).order_by(
                Message.created_at.desc(), Message.id.desc()
            )
            if request.selection:
                self._validate_selection(session, descending, request.selection)
            history = list(session.scalars(descending.limit(self.history_limit - 1)))
            message = Message(
                tenant_id=context.tenant_id,
                conversation_id=conversation.id,
                role="user",
                content=request.message,
                created_at=datetime.now(UTC),
            )
            conversation.updated_at = message.created_at
            session.add(message)
            session.flush()
            return ChatTurn(
                conversation.id,
                message.id,
                [
                    (entry.role, entry.content)
                    for entry in reversed(history)
                    if not restricted_contract_reply(entry, context)
                ]
                + [("user", request.message)],
                request.selection,
            )

    def save_assistant(
        self, context: TenantContext, turn: ChatTurn, answer: Answer, metadata: dict
    ) -> UUID:
        with self.database.tenant(context.tenant_id) as session:
            conversation = self._owned(session, context, turn.conversation_id, lock=True)
            message = Message(
                tenant_id=context.tenant_id,
                conversation_id=conversation.id,
                role="assistant",
                content=answer.content,
                sources=[source.model_dump(mode="json") for source in answer.sources],
                clarification=answer.clarification.model_dump(mode="json")
                if answer.clarification
                else None,
                tool_summary=metadata["tools"],
                created_at=datetime.now(UTC),
            )
            session.add(message)
            conversation.updated_at = message.created_at
            self.record_request(session, context, turn, metadata)
            session.flush()
            return message.id

    def record_failure(self, context: TenantContext, turn: ChatTurn, metadata: dict) -> None:
        with self.database.tenant(context.tenant_id) as session:
            self.record_request(session, context, turn, metadata)

    def list(
        self, context: TenantContext, filters: ConversationFilters
    ) -> Page[ConversationSummary]:
        with self.database.tenant(context.tenant_id) as session:
            statement = select(Conversation).where(
                Conversation.tenant_id == context.tenant_id,
                Conversation.user_id == context.user_id,
            )
            order = (Conversation.updated_at, Conversation.id)
            if filters.sort.startswith("-"):
                order = tuple(column.desc() for column in order)
            rows, total = page_rows(session, statement, filters, order)
            return Page[ConversationSummary](
                items=[
                    ConversationSummary.model_validate(row, from_attributes=True) for (row,) in rows
                ],
                page=filters.page,
                page_size=filters.page_size,
                total=total,
            )

    def get(self, context: TenantContext, conversation_id: UUID) -> ConversationDetail:
        with self.database.tenant(context.tenant_id) as session:
            conversation = self._owned(session, context, conversation_id)
            rows = session.scalars(
                message_query(conversation_id).order_by(Message.created_at, Message.id)
            )
            return ConversationDetail(
                id=conversation.id,
                title=conversation.title,
                messages=[message_out(row, context) for row in rows],
            )

    @staticmethod
    def _owned(
        session: Session, context: TenantContext, conversation_id: UUID, *, lock: bool = False
    ) -> Conversation:
        query = select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.user_id == context.user_id,
        )
        conversation = session.scalar(query.with_for_update() if lock else query)
        if conversation is None:
            raise Problem("NOT_FOUND")
        return conversation

    @staticmethod
    def _validate_selection(session: Session, descending, selection: Selection) -> None:
        latest = session.scalar(descending.limit(1))
        if latest is None or latest.role != "assistant" or not latest.clarification:
            raise Problem("NOT_FOUND")
        options = Clarification.model_validate(latest.clarification)
        model = Supplier if selection.kind == "supplier" else Material
        if (
            selection.kind != options.kind
            or selection.id not in {option.id for option in options.options}
            or not get(session, model, selection.id)
        ):
            raise Problem("NOT_FOUND")

    @staticmethod
    def record_request(
        session: Session, context: TenantContext, turn: ChatTurn, metadata: dict
    ) -> None:
        audit(
            session,
            "chat.request",
            context,
            params={
                "conversation_id": str(turn.conversation_id),
                "tools_exposed": metadata["tools_exposed"],
            },
            result_summary=metadata["outcome"],
            model=metadata.get("model"),
            tokens_in=metadata["tokens_in"],
            tokens_out=metadata["tokens_out"],
            latency_ms=metadata["latency_ms"],
        )


def message_query(conversation_id: UUID):
    return select(Message).where(Message.conversation_id == conversation_id)


def restricted_contract_reply(message: Message, context: TenantContext) -> bool:
    return Permission.VIEW not in context.permissions and any(
        source.get("type") == "document" for source in message.sources or []
    )


def message_out(message: Message, context: TenantContext) -> MessageOut:
    restricted = restricted_contract_reply(message, context)
    return MessageOut(
        id=message.id,
        role=message.role,
        content=REDACTED_CONTRACT_REPLY if restricted else message.content,
        sources=[] if restricted else (message.sources or []),
        clarification=message.clarification,
        created_at=message.created_at,
    )
