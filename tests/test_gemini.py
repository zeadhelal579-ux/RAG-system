"""Check the installed Gemini SDK wire format without sending an external request."""

import json
from secrets import token_urlsafe

import httpx2
import pytest
from google.genai import types
from pydantic import ValidationError

from app.api.schemas.review import MAX_ITEMS
from app.capture.pipeline import InvoicePipeline
from app.capture.schemas import RawInvoice
from app.core.config import Settings
from app.core.contract import Permission
from app.llm.client import ChatPrompt, Exchange
from app.llm.gemini_client import GeminiClient
from app.tools.registry import Registry


def test_gemini_wire_keeps_vision_tool_free_and_replays_function_response(monkeypatch):
    monkeypatch.delenv("SSLKEYLOGFILE", raising=False)
    requests = []

    def respond(request):
        body = json.loads(request.content)
        requests.append(body)
        if len(requests) == 1:
            part = {
                "functionCall": {
                    "id": "fixture-call",
                    "name": "search_suppliers",
                    "args": {"name": "أحمد"},
                },
                "thoughtSignature": "dGVzdA==",
            }
        elif len(requests) == 2:
            part = {"text": "READY"}
        else:
            part = {
                "text": json.dumps(
                    {
                        "supplier_name": "أحمد حسن",
                        "invoice_date": "٣ نوفمبر ٢٠٢٦",
                        "currency": "ج.م",
                        "total_amount": "١٢٦٬٠٠٠٫٥٠ ج.م",
                        "items": [],
                    }
                )
            }
        return httpx2.Response(
            200, json={"candidates": [{"content": {"role": "model", "parts": [part]}}]}
        )

    settings = Settings(
        _env_file=None,
        database_url="postgresql+psycopg://test@localhost/test",
        jwt_secret=token_urlsafe(48),
        gemini_api_key=token_urlsafe(24),
        gemini_model="transport-fixture",
        llm_max_retries=0,
    )
    mock = httpx2.Client(transport=httpx2.MockTransport(respond))
    provider = GeminiClient(settings, http_options=types.HttpOptions(httpx_client=mock))
    try:
        tools = Registry.declarations(frozenset({Permission.ASK}))
        history = [("user", "اسأل عن أحمد")]
        first = provider.chat(ChatPrompt(history, "Read only.", tools))
        assert first.calls[0].name == "search_suppliers"
        assert (
            provider.chat(
                ChatPrompt(
                    history,
                    "Read only.",
                    tools,
                    [Exchange(first, [{"status": "ok", "data": {"supplier": "أحمد"}}])],
                )
            ).text
            == "READY"
        )
        result = InvoicePipeline(provider).extract(b"%PDF-1.7", "application/pdf")
    finally:
        provider.close()
        mock.close()

    assert [tool["name"] for tool in requests[0]["tools"][0]["functionDeclarations"]] == [
        "search_suppliers",
        "get_last_purchase_order",
        "get_purchase_orders",
    ]
    assert requests[1]["contents"][1]["parts"][0]["thoughtSignature"] == "dGVzdA=="
    assert requests[1]["contents"][2]["role"] == "user"
    reply = requests[1]["contents"][2]["parts"][0]["functionResponse"]
    assert reply["id"] == "fixture-call" and reply["response"]["status"] == "ok"
    assert "tools" not in requests[2]
    assert requests[2]["contents"][0]["parts"][1]["inlineData"]["mime_type"] == "application/pdf"
    assert requests[2]["generationConfig"]["responseMimeType"] == "application/json"
    schema = requests[2]["generationConfig"]["responseJsonSchema"]
    assert schema["properties"]["items"]["type"] == "array"
    assert "maxItems" not in schema["properties"]["items"]
    assert result.snapshot.header.total_amount == "126000.50"
    assert result.snapshot.header.currency == "EGP"
    assert result.snapshot.header.invoice_date == "2026-11-03"


def test_capture_still_rejects_over_limit_model_output():
    with pytest.raises(ValidationError) as error:
        RawInvoice.model_validate_json(json.dumps({"items": [{}] * (MAX_ITEMS + 1)}))

    assert error.value.errors()[0]["type"] == "too_long"
