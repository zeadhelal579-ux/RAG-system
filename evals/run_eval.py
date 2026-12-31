"""Evaluate the configured Gemini model against known synthetic questions and invoices."""

import argparse
import json
from datetime import datetime
from mimetypes import guess_type
from pathlib import Path
from time import monotonic
from uuid import uuid4
from zoneinfo import ZoneInfo

from app.api.schemas.chat import ChatRequest
from app.api.schemas.review import Header, Snapshot
from app.capture.pipeline import InvalidExtraction, InvoicePipeline
from app.core.config import Settings
from app.core.contract import Permission
from app.core.tenant import TenantContext
from app.db.session import Database
from app.llm.answers import UNAVAILABLE
from app.llm.client import LlmUnavailable
from app.llm.gemini_client import GeminiClient
from app.llm.orchestrator import Orchestrator
from app.models import Document, User
from app.repositories.base import get
from app.services.conversation_service import ConversationService
from app.services.review_view import assess, resolve_catalog_matches
from app.tools.registry import Registry
from evals.metrics import ask_metrics, capture_metrics, invoice_fields
from scripts.seed_data import key


def ask_case(database: Database, orchestrator: Orchestrator, case: dict) -> dict:
    started = monotonic()
    subject = case.get("account", "owner")
    user_id, tenant_id = key(f"eval/user/{subject}"), key("eval")
    with database.tenant(tenant_id) as session:
        user = get(session, User, user_id)
        if user is None:
            raise ValueError(
                "Seed the isolated evaluation company with scripts.seed --company eval"
            )
        context = TenantContext(
            tenant_id,
            user_id,
            user.role,
            frozenset(Permission(value) for value in user.permissions),
            uuid4().hex,
        )
    conversation = orchestrator.conversations.prepare_turn(
        context, ChatRequest(message=case["message"])
    )
    events = [
        (name.removeprefix("event: "), json.loads(data.removeprefix("data: ")))
        for frame in orchestrator.stream(context, conversation)
        for name, data in [frame.strip().splitlines()]
    ]
    sources = [
        source for name, payload in events if name == "sources" for source in payload["sources"]
    ]
    observed_tools = [
        payload["tool"] for name, payload in events if name == "status" and "tool" in payload
    ]
    text = "".join(payload["text"] for name, payload in events if name == "token")
    actual, ending = "no_data", events[-1][0]
    if ending == "error":
        actual = events[-1][1]["error"]["code"]
    elif sources:
        actual = "answer"
    elif any(name == "clarification" for name, _ in events):
        actual = "clarification"
    elif text == UNAVAILABLE:
        actual = "unavailable"
    expected = case.get("snapshot")
    snapshot_matches = expected is None or any(
        all(source["snapshot"].get(field) == value for field, value in expected.items())
        for source in sources
    )
    expected_tool = case.get("tool")
    return {
        "id": case["id"],
        "expected": case["outcome"],
        "actual": actual,
        "matches": actual == case["outcome"],
        "tools": observed_tools,
        "tool_matches": expected_tool in observed_tools if expected_tool else not observed_tools,
        "snapshot_matches": snapshot_matches,
        "sources": len(sources),
        "latency_ms": int((monotonic() - started) * 1000),
    }


def capture_case(
    database: Database, pipeline: InvoicePipeline, case: dict, directory: Path, timezone: ZoneInfo
) -> dict:
    started = monotonic()
    file = (directory / case["file"]).resolve()
    if not file.is_relative_to(directory.resolve()):
        raise ValueError("The invoice file must be under the evaluation directory")
    mime, _ = guess_type(file)
    if mime not in ("application/pdf", "image/png", "image/jpeg"):
        raise ValueError("Unsupported invoice evaluation file")
    error = None
    blocking, warnings = [], []
    try:
        extraction = pipeline.extract(file.read_bytes(), mime)
    except (InvalidExtraction, LlmUnavailable) as exc:
        error = type(exc).__name__
        actual = Snapshot(header=Header(), items=[])
    else:
        actual = extraction.snapshot
        with database.tenant(key("eval")) as session:
            resolve_catalog_matches(session, actual)
            subject = Document(id=uuid4(), tenant_id=key("eval"))
            result = assess(
                session, subject, actual, datetime.now(timezone).date()
            ).findings.summary()
        blocking = [
            check.code for check in result.checks if not check.ok and check.severity == "blocking"
        ]
        warnings = [
            check.code for check in result.checks if not check.ok and check.severity == "warning"
        ]
    good, expected = invoice_fields(case["expected"], actual)
    if error:
        good = {field: 0 for field in expected}
    incorrect = good != expected
    return {
        "id": case["id"],
        "quality": case["quality"],
        "error": error,
        "good_fields": good,
        "expected_fields": expected,
        "blocking": blocking,
        "warnings": warnings,
        "incorrect": incorrect,
        "false_accept": error is None and incorrect and not (blocking or warnings),
        "latency_ms": int((monotonic() - started) * 1000),
    }


def read_manifest(path: Path) -> list[dict]:
    return [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path(".local/evals"))
    parser.add_argument("--output", type=Path, default=Path(".local/evals/report.json"))
    parser.add_argument("--only", choices=("ask", "capture", "all"), default="all")
    parser.add_argument("--limit", type=int, choices=range(1, 36), metavar="1..35")
    args = parser.parse_args()
    settings = Settings()
    if not settings.gemini_api_key.get_secret_value():
        parser.error("Set GEMINI_API_KEY and GEMINI_MODEL before running live evaluation")
    database = Database(settings.database_url.get_secret_value())
    timezone = ZoneInfo(settings.app_timezone)
    client = GeminiClient(settings)
    report = {"model": settings.gemini_model, "measured_at": datetime.now(timezone).isoformat()}
    try:
        if args.only in ("ask", "all"):
            registry = Registry(database, timezone, settings.tool_max_rows)
            conversations = ConversationService(database, settings.chat_history_messages)
            orchestrator = Orchestrator(
                client, registry, conversations, settings.llm_max_tool_steps
            )
            questions = read_manifest(args.input / "golden_questions.jsonl")[: args.limit]
            records = [ask_case(database, orchestrator, case) for case in questions]
            report["ask"] = {"metrics": ask_metrics(records), "cases": records}
        if args.only in ("capture", "all"):
            pipeline = InvoicePipeline(client)
            manifest = read_manifest(args.input / "golden_invoices.jsonl")[: args.limit]
            records = [
                capture_case(database, pipeline, case, args.input, timezone) for case in manifest
            ]
            report["capture"] = {
                "metrics": capture_metrics(records),
                "by_quality": {
                    quality: capture_metrics([row for row in records if row["quality"] == quality])
                    for quality in sorted({row["quality"] for row in records})
                },
                "cases": records,
            }
    finally:
        client.close()
        database.engine.dispose()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Saved live evaluation to {args.output}")


if __name__ == "__main__":
    main()
