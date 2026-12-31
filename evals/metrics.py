"""Calculate exact snapshot, field-accuracy, false-accept and latency metrics."""

from collections import Counter
from math import ceil

from app.api.schemas.review import Snapshot
from app.core.contract import HEADER_FIELDS, ITEM_FIELDS


def invoice_fields(expected: dict, actual: Snapshot) -> tuple[dict[str, int], dict[str, int]]:
    good, totals = Counter(), Counter()
    for name in HEADER_FIELDS:
        totals[name] += 1
        good[name] += getattr(actual.header, name) == expected[name]
    for index in range(max(len(expected["items"]), len(actual.items))):
        for name in ITEM_FIELDS:
            totals[name] += 1
            present = index < len(actual.items) and index < len(expected["items"])
            good[name] += (
                present and getattr(actual.items[index], name) == expected["items"][index][name]
            )
    return dict(good), dict(totals)


def fraction(numerator: int, denominator: int) -> float | None:
    return round(numerator / denominator, 4) if denominator else None


def latencies(records: list[dict]) -> dict:
    values = sorted(row["latency_ms"] for row in records)
    return {
        f"p{percent}_ms": values[ceil(len(values) * percent / 100) - 1] if values else None
        for percent in (50, 95)
    }


def ask_metrics(records: list[dict]) -> dict:
    answers = [row for row in records if row["expected"] == "answer"]
    found = [row for row in records if row["actual"] == "answer"]
    abstentions = [row for row in records if row["expected"] == "no_data"]
    return {
        "cases": len(records),
        "outcome_accuracy": fraction(sum(row["matches"] for row in records), len(records)),
        "tool_accuracy": fraction(sum(row["tool_matches"] for row in records), len(records)),
        "snapshot_accuracy": fraction(
            sum(row["snapshot_matches"] for row in answers), len(answers)
        ),
        "answer_source_rate": fraction(sum(row["sources"] > 0 for row in found), len(found)),
        "no_data_accuracy": fraction(sum(row["matches"] for row in abstentions), len(abstentions)),
        **latencies(records),
    }


def capture_metrics(records: list[dict]) -> dict:
    good, expected = Counter(), Counter()
    for row in records:
        good.update(row["good_fields"])
        expected.update(row["expected_fields"])
    errors = sum(bool(row["error"]) for row in records)
    incorrect_extractions = sum(row["incorrect"] and row["error"] is None for row in records)
    false_accepts = sum(row["false_accept"] for row in records)
    return {
        "cases": len(records),
        "errors": errors,
        "failure_rate": fraction(errors, len(records)),
        "field_accuracy": fraction(good.total(), expected.total()),
        "field_accuracy_by_name": {name: fraction(good[name], expected[name]) for name in expected},
        "incorrect_extractions": incorrect_extractions,
        "false_accepts": false_accepts,
        "false_accept_rate": fraction(false_accepts, incorrect_extractions),
        **latencies(records),
    }
