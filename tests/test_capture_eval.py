# Protect invoice evaluation against catalogue and metric regressions.

import json
from copy import deepcopy
from zoneinfo import ZoneInfo

from app.capture.pipeline import InvoicePipeline
from app.db.session import Database
from app.llm.client import ModelTurn
from evals.cases import invoice_cases
from evals.metrics import capture_metrics
from evals.run_eval import capture_case
from scripts.seed import seed_company
from scripts.seed_data import SUPPLIERS


def test_capture_eval_respects_review_catalogue_and_warnings(postgres_url, model, tmp_path):
    case = invoice_cases()[1]
    (tmp_path / case["file"]).write_bytes(b"synthetic input for the fake model")
    payload = deepcopy(case["expected"])
    payload["supplier_name"] = SUPPLIERS[0].aliases[0]
    model.extraction_steps.append(ModelTurn(text=json.dumps(payload)))
    payload["items"][0]["description"] = "خامة غير معروفة"
    model.extraction_steps.append(ModelTurn(text=json.dumps(payload)))
    database = Database(postgres_url)
    pipeline = InvoicePipeline(model)
    timezone = ZoneInfo("Africa/Cairo")

    try:
        with database.system() as session:
            seed_company(session, "eval", "unused-test-password-hash")
        unflagged = capture_case(database, pipeline, case, tmp_path, timezone)
        warned = capture_case(database, pipeline, case, tmp_path, timezone)
    finally:
        database.engine.dispose()

    assert unflagged["blocking"] == []
    assert unflagged["warnings"] == []
    assert unflagged["false_accept"] is True
    assert warned["blocking"] == []
    assert warned["warnings"] == ["MATERIAL_UNKNOWN"]
    assert warned["false_accept"] is False


def test_capture_metrics_exclude_provider_failures_from_false_accept_denominator():
    unflagged = {
        "error": None,
        "incorrect": True,
        "false_accept": True,
        "good_fields": {"invoice_number": 0},
        "expected_fields": {"invoice_number": 1},
        "latency_ms": 20,
    }
    failed = {**unflagged, "error": "LlmUnavailable", "false_accept": False}

    metrics = capture_metrics([unflagged, failed])

    assert metrics["failure_rate"] == 0.5
    assert metrics["false_accepts"] == metrics["incorrect_extractions"] == 1
    assert metrics["false_accept_rate"] == 1.0
    assert metrics["field_accuracy"] == 0.0
    assert capture_metrics([failed])["false_accept_rate"] is None
