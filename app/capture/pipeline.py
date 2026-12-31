"""Validate Gemini invoice output before handing normalized data to human review."""

from dataclasses import dataclass
from time import monotonic

from pydantic import ValidationError

from app.api.schemas.review import Snapshot
from app.capture.normalize import normalize_invoice
from app.capture.schemas import RawInvoice, invoice_response_schema
from app.llm.client import ExtractPrompt, LlmClient, Usage
from app.llm.prompts import CAPTURE_INSTRUCTION, CAPTURE_SYSTEM


class InvalidExtraction(Exception):
    pass


@dataclass(frozen=True)
class Extraction:
    snapshot: Snapshot
    usage: Usage | None
    latency_ms: int


class InvoicePipeline:
    def __init__(self, client: LlmClient):
        self.client = client

    def extract(self, data: bytes, mime_type: str) -> Extraction:
        started = monotonic()
        prompt = ExtractPrompt(
            CAPTURE_SYSTEM,
            CAPTURE_INSTRUCTION,
            data,
            mime_type,
            invoice_response_schema(),
        )
        for _ in range(2):
            reply = self.client.extract(prompt)
            if reply.calls:
                continue
            try:
                raw = RawInvoice.model_validate_json(reply.text)
            except ValidationError:
                continue
            return Extraction(
                normalize_invoice(raw), reply.usage, int((monotonic() - started) * 1000)
            )
        raise InvalidExtraction()
