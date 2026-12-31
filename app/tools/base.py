"""Define validated tool argument types and provider-independent results."""

from dataclasses import dataclass, field
from typing import Literal

from app.api.schemas.chat import Candidate, Source


@dataclass(frozen=True)
class ToolResult:
    status: Literal["ok", "ambiguous", "not_found", "invalid_arguments"]
    data: dict = field(default_factory=dict)
    candidates: list[Candidate] = field(default_factory=list)
    sources: list[Source] = field(default_factory=list)
    candidate_kind: Literal["supplier", "material"] | None = None
    truncated: bool = False

    def for_model(self) -> dict:
        return {"status": self.status, "data": self.data, "truncated": self.truncated}


NOT_FOUND = ToolResult("not_found")
INVALID = ToolResult("invalid_arguments")
MAX_SOURCES = 5
