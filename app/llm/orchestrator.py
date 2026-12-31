"""Run bounded, permission-checked Ask turns and publish persisted SSE results."""

import json
import logging
from collections.abc import Iterator
from dataclasses import dataclass, field
from time import monotonic

from app.core.audit import audit
from app.core.errors import Problem
from app.core.tenant import TenantContext
from app.llm import answers
from app.llm.client import ChatPrompt, Exchange, LlmClient, LlmUnavailable, ModelTurn
from app.llm.events import event
from app.llm.prompts import ASK_PROMPT, RANK_CONTRACT_PASSAGES
from app.services.conversation_service import Answer, ChatTurn, ConversationService
from app.tools.base import INVALID, ToolResult
from app.tools.registry import TOOLS, Registry

LOG = logging.getLogger("bayan.chat")
MAX_CHUNK_CHARS = 120
CHAT_DEADLINE_SECONDS = 140


@dataclass
class Trace:
    exposed: list[str]
    started: float = field(default_factory=monotonic)
    tools: list[dict] = field(default_factory=list)
    model: str | None = None
    tokens_in: int = 0
    tokens_out: int = 0

    def observe(self, turn: ModelTurn) -> None:
        if turn.usage:
            self.model = turn.usage.model
            self.tokens_in += turn.usage.tokens_in
            self.tokens_out += turn.usage.tokens_out

    def metadata(self, outcome: str) -> dict:
        return {
            "tools_exposed": self.exposed,
            "tools": self.tools,
            "outcome": outcome,
            "model": self.model,
            "tokens_in": self.tokens_in,
            "tokens_out": self.tokens_out,
            "latency_ms": int((monotonic() - self.started) * 1000),
        }


class Orchestrator:
    def __init__(
        self,
        client: LlmClient,
        registry: Registry,
        conversations: ConversationService,
        max_steps: int,
    ):
        self.client = client
        self.registry = registry
        self.conversations = conversations
        self.max_steps = max_steps

    def stream(self, context: TenantContext, turn: ChatTurn) -> Iterator[str]:
        conversation_id = str(turn.conversation_id)
        yield event(
            "start", {"conversation_id": conversation_id, "message_id": str(turn.user_message_id)}
        )
        declarations = self.registry.declarations(
            context.permissions, include_documents=self.registry.contract_search is not None
        )
        trace = Trace([entry["name"] for entry in declarations])
        try:
            yield event("status", {"phase": "understanding"})
            answer = yield from self._run(context, turn, trace, declarations)
            outcome = (
                "clarification"
                if answer.clarification
                else "answer"
                if answer.sources
                else "no_data"
            )
            message_id = self.conversations.save_assistant(
                context, turn, answer, trace.metadata(outcome)
            )
        except LlmUnavailable as exc:
            code = "RATE_LIMITED" if exc.rate_limited else "LLM_UNAVAILABLE"
            yield self._error(context, turn, trace, code)
            return
        except Exception as exc:
            LOG.error("chat_failed request_id=%s type=%s", context.request_id, type(exc).__name__)
            yield self._error(context, turn, trace, "INTERNAL_ERROR")
            return
        if answer.clarification:
            yield event("clarification", answer.clarification)
        else:
            yield event("status", {"phase": "writing"})
            for offset in range(0, len(answer.content), MAX_CHUNK_CHARS):
                yield event("token", {"text": answer.content[offset : offset + MAX_CHUNK_CHARS]})
            if answer.sources:
                yield event(
                    "sources",
                    {"sources": [source.model_dump(mode="json") for source in answer.sources]},
                )
        yield event("done", {"conversation_id": conversation_id, "message_id": str(message_id)})

    def _run(
        self, context: TenantContext, turn: ChatTurn, trace: Trace, declarations: list[dict]
    ) -> Iterator[str]:
        system = ASK_PROMPT
        if turn.selection:
            system += f"\nVerified {turn.selection.kind} selection: {turn.selection.id}."
        exchanges: list[Exchange] = []
        results: list[tuple[str, ToolResult]] = []
        deadline = trace.started + CHAT_DEADLINE_SECONDS
        remaining = self.max_steps
        for _ in range(self.max_steps + 1):
            response = self.client.chat(
                ChatPrompt(
                    turn.history,
                    system,
                    declarations if remaining else [],
                    list(exchanges),
                    deadline,
                )
            )
            trace.observe(response)
            if not response.calls or not remaining:
                return answers.render(results, response.text)
            replies = []
            for call in response.calls:
                if not remaining:
                    replies.append(INVALID.for_model())
                    continue
                remaining -= 1
                allowed = call.name in trace.exposed
                if allowed:
                    yield event("status", {"phase": "looking_up", "tool": call.name})
                result = self.registry.execute(
                    context, call, turn.selection, question=turn.history[-1][1], deadline=deadline
                )
                self._audit_tool(context, call.name, result, trace)
                if result.status == "ambiguous":
                    return answers.clarify(result)
                if allowed and call.name == "search_documents":
                    return self._cite_contract(context, turn, result, trace)
                results.append((call.name, result))
                replies.append(result.for_model())
            exchanges.append(Exchange(response, replies))
        return answers.render(results, "")

    def _cite_contract(
        self, context: TenantContext, turn: ChatTurn, result: ToolResult, trace: Trace
    ) -> Answer:
        no_evidence = Answer("ملقتش بند في العقود المتاحة يجاوب عن السؤال.", [])
        if not result.sources:
            return no_evidence
        question = turn.history[-1][1]
        candidates = [
            {"number": index, "file": source.ref, **source.snapshot}
            for index, source in enumerate(result.sources, 1)
        ]
        content = json.dumps({"question": question, "passages": candidates}, ensure_ascii=False)
        response = self.client.chat(
            ChatPrompt(
                [("user", content)],
                RANK_CONTRACT_PASSAGES,
                [],
                deadline=trace.started + CHAT_DEADLINE_SECONDS,
            )
        )
        trace.observe(response)
        choice = response.text.strip()
        if response.calls or choice not in {str(i) for i in range(1, len(candidates) + 1)}:
            return no_evidence
        source = result.sources[int(choice) - 1]
        search = self.registry.contract_search
        if (
            not search
            or not source.document_id
            or not search.is_current(context, source.document_id)
        ):
            return no_evidence
        return Answer(
            f"من صفحة {source.snapshot['page']} في العقد:\n{source.snapshot['passage']}", [source]
        )

    def _audit_tool(
        self, context: TenantContext, name: str, result: ToolResult, trace: Trace
    ) -> None:
        safe_name = name if name in TOOLS else "unknown"
        trace.tools.append({"name": safe_name, "status": result.status})
        with self.registry.database.tenant(context.tenant_id) as session:
            audit(session, "chat.tool_call", context, tool=safe_name, result_summary=result.status)

    def _error(self, context: TenantContext, turn: ChatTurn, trace: Trace, code: str) -> str:
        try:
            self.conversations.record_failure(context, turn, trace.metadata(code))
        except Exception as exc:
            LOG.error(
                "chat_audit_failed request_id=%s type=%s", context.request_id, type(exc).__name__
            )
        return event("error", Problem(code).envelope(context.request_id))
