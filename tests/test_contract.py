"""Compare route and vocabulary contracts with the existing V1 frontend."""

import json
import re
from pathlib import Path
from secrets import token_urlsafe

from app.core.config import Settings
from app.core.contract import API_CATALOG
from app.main import create_app
from scripts.export_contract import contract

BACKEND = Path(__file__).resolve().parents[1]


def test_openapi_matches_catalog(model, tmp_path):
    settings = Settings(
        _env_file=None,
        database_url="postgresql+psycopg://test@localhost/test",
        jwt_secret=token_urlsafe(48),
        storage_root=tmp_path,
    )
    paths = create_app(settings, model).openapi()["paths"]
    actual = {
        (method.upper(), path, detail["operationId"], bool(detail.get("security")))
        for path, mapping in paths.items()
        for method, detail in mapping.items()
    }
    assert actual == {
        (method, path, name, bool(permission)) for name, method, path, permission in API_CATALOG
    }
    assert "text/event-stream" in paths["/chat"]["post"]["responses"]["200"]["content"]


def test_export_and_frontend_vocabulary_match():
    exported = json.loads((BACKEND / "docs" / "contract.json").read_text(encoding="utf-8"))
    assert exported == json.loads(json.dumps(contract()))
    frontend_path = BACKEND.parent / "front-end" / "src" / "shared" / "contract.ts"
    if not frontend_path.exists():
        return
    frontend = frontend_path.read_text(encoding="utf-8")
    for ts_name, json_key in {
        "PERMISSIONS": "permissions",
        "ROLES": "roles",
        "ERROR_CODES": "errors",
        "DOCUMENT_TYPES": "document_types",
        "DOCUMENT_STATUSES": "document_statuses",
        "FAILURE_CODES": "failure_codes",
        "JOB_STATUSES": "job_statuses",
        "REVIEW_STATUSES": "review_statuses",
        "SSE_EVENTS": "sse_events",
        "SOURCE_TYPES": "source_types",
        "CHAT_PHASES": "chat_phases",
        "HEADER_FIELDS": "header_fields",
        "ITEM_FIELDS": "item_fields",
    }.items():
        matched = re.search(rf"export const {ts_name} = \[(.*?)\] as const;", frontend, re.S)
        assert re.findall(r'"(.*?)"', matched[1]) == list(exported[json_key]), ts_name
