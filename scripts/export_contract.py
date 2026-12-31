"""Export the shared vocabulary and route catalogue as stable JSON."""

import json
from pathlib import Path

from app.core.contract import (
    API_CATALOG,
    FLAG_SEVERITY,
    HEADER_FIELDS,
    ITEM_FIELDS,
    ROLE_PRESETS,
    SSE_EVENTS,
    TOOL_PERMISSIONS,
    DocumentStatus,
    DocumentType,
    FailureCode,
    Permission,
)
from app.core.errors import ERRORS


def contract() -> dict:
    return {
        "permissions": [entry.value for entry in Permission],
        "roles": ROLE_PRESETS,
        "document_types": [entry.value for entry in DocumentType],
        "document_statuses": [entry.value for entry in DocumentStatus],
        "job_statuses": ["queued", "running", "succeeded", "failed"],
        "review_statuses": ["pending", "approved", "rejected"],
        "failure_codes": [entry.value for entry in FailureCode],
        "errors": {code: status for code, (status, _) in ERRORS.items()},
        "sse_events": SSE_EVENTS,
        "chat_phases": ["understanding", "looking_up", "writing"],
        "source_types": [
            "purchase_order",
            "supplier_summary",
            "price_history",
            "document",
            "generated_document",
        ],
        "flag_severity": FLAG_SEVERITY,
        "header_fields": HEADER_FIELDS,
        "item_fields": ITEM_FIELDS,
        "tool_permissions": TOOL_PERMISSIONS,
        "api": [
            {"id": name, "method": method, "path": path, "permission": permission}
            for name, method, path, permission in API_CATALOG
        ],
    }


def main() -> None:
    destination = Path(__file__).resolve().parents[1] / "docs" / "contract.json"
    destination.parent.mkdir(exist_ok=True)
    destination.write_text(
        json.dumps(contract(), indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
