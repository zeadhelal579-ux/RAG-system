"""Define the provider boundary for chat tool selection and tool-free extraction."""

from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

EMBEDDING_DIMENSIONS = 768
EmbeddingTask = Literal["RETRIEVAL_DOCUMENT", "RETRIEVAL_QUERY"]


class DocumentEmbedder(Protocol):
    embedding_model: str

    def embed(
        self, texts: list[str], task: EmbeddingTask, *, deadline: float | None = None
    ) -> list[list[float]]: ...


class LlmUnavailable(Exception):
    def __init__(self, *, rate_limited: bool = False, unconfigured: bool = False):
        super().__init__("Language model unavailable")
        self.rate_limited = rate_limited
        self.unconfigured = unconfigured


@dataclass(frozen=True)
class Usage:
    model: str
    tokens_in: int = 0
    tokens_out: int = 0


@dataclass(frozen=True)
class FunctionCall:
    name: str
    arguments: dict[str, Any]
    id: str | None = None


@dataclass(frozen=True)
class ModelTurn:
    calls: tuple[FunctionCall, ...] = ()
    text: str = ""
    native_content: Any = None
    usage: Usage | None = None


@dataclass(frozen=True)
class Exchange:
    turn: ModelTurn
    replies: list[dict]


@dataclass(frozen=True)
class ChatPrompt:
    history: list[tuple[str, str]]
    system: str
    declarations: list[dict]
    exchanges: list[Exchange] = field(default_factory=list)
    deadline: float | None = None


@dataclass(frozen=True)
class ExtractPrompt:
    system: str
    instruction: str
    data: bytes
    mime_type: str
    schema: dict


class LlmClient(Protocol):
    def chat(self, prompt: ChatPrompt) -> ModelTurn: ...
    def extract(self, prompt: ExtractPrompt) -> ModelTurn: ...
    def close(self) -> None: ...
