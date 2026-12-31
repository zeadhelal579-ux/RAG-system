"""Map private conversation threads and their stored SSE results."""

from uuid import UUID

from sqlalchemy import CheckConstraint, Index, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, Owned, Updated, reference, tenant_key


class Conversation(Owned, Updated, Base):
    __tablename__ = "conversations"
    __table_args__ = (tenant_key(), reference("user_id", "users"))

    user_id: Mapped[UUID]
    title: Mapped[str] = mapped_column(Text)


class Message(Owned, Base):
    __tablename__ = "messages"
    __table_args__ = (
        tenant_key(),
        reference("conversation_id", "conversations", ondelete="CASCADE"),
        CheckConstraint("role IN ('user', 'assistant')", name="role"),
    )

    conversation_id: Mapped[UUID]
    role: Mapped[str] = mapped_column(Text)
    content: Mapped[str] = mapped_column(Text)
    sources: Mapped[list | None] = mapped_column(JSONB(none_as_null=True))
    clarification: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    tool_summary: Mapped[list | None] = mapped_column(JSONB(none_as_null=True))


Index(
    "ix_conv_tenant_user_updated",
    Conversation.tenant_id,
    Conversation.user_id,
    Conversation.updated_at.desc(),
)
Index("ix_messages_conv_created", Message.tenant_id, Message.conversation_id, Message.created_at)
