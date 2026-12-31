"""Expose the Ask stream and private conversation history."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse

from app.api.deps import require_permission
from app.api.schemas.chat import ChatRequest, ConversationDetail, ConversationSummary
from app.api.schemas.common import Page
from app.core.contract import Permission
from app.core.tenant import TenantContext
from app.services.conversation_service import ConversationFilters

router = APIRouter(tags=["chat"])
Asker = Annotated[TenantContext, Depends(require_permission(Permission.ASK))]


@router.post(
    "/chat",
    response_class=StreamingResponse,
    operation_id="API-04",
    responses={200: {"content": {"text/event-stream": {"schema": {"type": "string"}}}}},
)
def chat(request: Request, context: Asker, payload: ChatRequest) -> StreamingResponse:
    request.app.state.rate_limit.check("chat", str(context.user_id))
    turn = request.app.state.conversations.prepare_turn(context, payload)
    return StreamingResponse(
        request.app.state.orchestrator.stream(context, turn),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no"},
    )


@router.get("/conversations", response_model=Page[ConversationSummary], operation_id="API-05")
def list_conversations(
    request: Request, context: Asker, filters: Annotated[ConversationFilters, Query()]
) -> Page[ConversationSummary]:
    return request.app.state.conversations.list(context, filters)


@router.get(
    "/conversations/{conversation_id}", response_model=ConversationDetail, operation_id="API-06"
)
def conversation(request: Request, context: Asker, conversation_id: UUID) -> ConversationDetail:
    return request.app.state.conversations.get(context, conversation_id)
