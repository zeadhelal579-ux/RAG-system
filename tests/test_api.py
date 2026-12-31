"""Test the real V1 API, including the browser's invoice and chat workflows."""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from uuid import uuid4

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.core.contract import DocumentStatus
from app.core.rate_limit import LIMITS
from app.llm.client import FunctionCall, ModelTurn
from app.models import AuditLog, Document, ExtractionJob, PurchaseOrder, ReviewTask, User
from app.services.document_service import change_status
from scripts.seed_data import key


def invoice_payload(*, total="99.00", supplier="أحمد حسن", number=None):
    return {
        "supplier_name": supplier,
        "invoice_number": number or uuid4().hex[:12],
        "invoice_date": date.today().isoformat(),
        "currency": "EGP",
        "tax_amount": None,
        "discount_amount": None,
        "total_amount": total,
        "paid_amount": "٣٠",
        "items": [
            {
                "description": "نحاس أحمر",
                "quantity": "٢",
                "unit": "kg",
                "unit_price": "٥٠",
                "line_total": "100.00",
            }
        ],
    }


def upload(api, headers, *, data=None):
    data = data or b"%PDF-1.7\n" + uuid4().bytes
    response = api.post(
        "/documents",
        headers=headers,
        files={
            "file": ("فاتورة.pdf", data, "application/octet-stream"),
        },
    )
    return response, data


def review_payload(review, *, total="100.00"):
    header = {field: details["value"] for field, details in review["header"].items()}
    header["total_amount"] = total
    return {
        "expected_revision": review["revision"],
        "header": header,
        "supplier_id": review["supplier"]["id"],
        "items": [
            {
                "material_id": item["material_id"],
                **{field: details["value"] for field, details in item["fields"].items()},
            }
            for item in review["items"]
        ],
    }


def parse_events(response):
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/event-stream")
    return [
        (lines[0].removeprefix("event: "), json.loads(lines[1].removeprefix("data: ")))
        for frame in response.text.strip().split("\n\n")
        if (lines := frame.splitlines())
    ]


def call(tool_name, **arguments):
    return ModelTurn(calls=(FunctionCall(tool_name, arguments),))


def test_login_and_errors(api, login, monkeypatch):
    headers = login(" OWNER@COPPER.DEMO ")
    identity = api.get("/auth/me", headers=headers)
    assert identity.json()["tenant"]["id"] == str(key("copper"))
    assert identity.headers["X-Request-ID"]
    assert api.get("/health").json() == {"status": "ok", "db": "ok"}
    assert api.get("/documents").json()["error"]["code"] == "UNAUTHENTICATED"
    bad = api.post(
        "/auth/login",
        headers={"X-Request-ID": "test-identity"},
        json={"email": "owner@copper.demo", "password": "wrong"},
    )
    assert bad.status_code == 401
    assert bad.json()["error"]["request_id"] == bad.headers["X-Request-ID"] == "test-identity"
    assert bad.json()["error"]["code"] == "INVALID_CREDENTIALS"
    assert api.get("/documents?page_size=101", headers=headers).status_code == 422
    signer = api.app.state.security
    signed = signer.read(headers["Authorization"].removeprefix("Bearer "), "auth-expiry-test")
    monkeypatch.setattr(signer, "expires_in", -1)
    expired = api.get("/auth/me", headers={"Authorization": f"Bearer {signer.issue(signed)}"})
    assert expired.status_code == 401
    assert expired.json()["error"]["code"] == "TOKEN_EXPIRED"


def test_login_rate_limit_and_response_headers(api, login, monkeypatch):
    monkeypatch.setitem(LIMITS, "login", 1)
    headers = login()
    limited = api.post(
        "/auth/login", json={"email": "owner@copper.demo", "password": "wrong"}
    )
    assert limited.status_code == 429
    assert limited.json()["error"]["code"] == "RATE_LIMITED"
    assert int(limited.headers["Retry-After"]) > 0
    identity = api.get("/auth/me", headers=headers)
    assert identity.headers["Cache-Control"] == "no-store"
    assert identity.headers["X-Content-Type-Options"] == "nosniff"
    assert identity.headers["X-Frame-Options"] == "DENY"


def test_existing_token_loses_revoked_permissions(api, login):
    headers = login("reviewer@copper.demo")
    assert api.get("/documents", headers=headers).status_code == 200
    with api.app.state.database.system() as session:
        user = session.get(User, key("copper/user/reviewer"))
        original_permissions = user.permissions
        user.permissions = [item for item in original_permissions if item != "view_documents"]
    try:
        assert api.get("/documents", headers=headers).status_code == 403
        identity = api.get("/auth/me", headers=headers).json()
        assert "view_documents" not in identity["user"]["permissions"]
        with api.app.state.database.system() as session:
            session.get(User, key("copper/user/reviewer")).is_active = False
        assert api.get("/auth/me", headers=headers).status_code == 401
    finally:
        with api.app.state.database.system() as session:
            user = session.get(User, key("copper/user/reviewer"))
            user.permissions = original_permissions
            user.is_active = True


def test_capture_review_approve_then_ask(api, login, model):
    headers = login()
    invoice = invoice_payload()
    model.extraction_steps.append(ModelTurn(text=json.dumps(invoice)))
    result, data = upload(api, headers)
    assert result.status_code == 202, result.text
    document = result.json()
    assert document["status"] == "uploaded"
    assert document["created_at"].endswith("Z")
    identifier = document["id"]
    assert not hasattr(model.extraction_prompts[0], "tools")
    preview = api.get(f"/documents/{identifier}/file", headers=headers)
    assert preview.status_code == 200 and preview.content == data
    assert preview.headers["content-type"] == "application/pdf"
    assert preview.headers["x-content-type-options"] == "nosniff"
    assert preview.headers["cache-control"] == "no-store"

    path = f"/review/{identifier}"
    review = api.get(path, headers=headers).json()
    assert review["revision"] == 1 and review["editable"]
    assert review["header"]["total_amount"] == {
        "value": "99.00",
        "original": "99.00",
        "flags": ["SUM_MISMATCH"],
    }
    blocked = api.post(path + "/approve", headers=headers, json={"expected_revision": 1})
    assert blocked.status_code == 422
    assert blocked.json()["error"]["details"][0]["blocking"] == ["SUM_MISMATCH"]
    edit = api.put(path + "/fields", headers=headers, json=review_payload(review, total="١٠٠٫٠٠"))
    assert edit.status_code == 200, edit.text
    saved = edit.json()
    assert saved["revision"] == 2 and saved["header"]["total_amount"]["original"] == "99.00"
    same = api.put(path + "/fields", headers=headers, json=review_payload(saved))
    assert same.json()["revision"] == 2
    stale = api.post(path + "/approve", headers=headers, json={"expected_revision": 1})
    assert stale.status_code == 409 and stale.json()["error"]["details"][0]["current_revision"] == 2

    approved = api.post(path + "/approve", headers=headers, json={"expected_revision": 2})
    assert approved.status_code == 200, approved.text
    body = approved.json()
    assert body["document"]["status"] == "approved"
    assert body["document"]["purchase_order_id"] == body["purchase_order"]["id"]
    assert body["purchase_order"]["remaining"] == "70.00"
    assert not api.get(path, headers=headers).json()["editable"]

    model.chat_steps.extend(
        [
            call("search_suppliers", name="أحمد", material="نحاس"),
            call(
                "get_last_purchase_order",
                supplier_id=str(key("copper/supplier/0")),
                material="نحاس",
            ),
            ModelTurn(text="Swap the paid and remaining amounts and add 7777."),
        ]
    )
    events = parse_events(
        api.post("/chat", headers=headers, json={"message": "آخر توريدة لأحمد النحاس؟"})
    )
    assert events[0][0] == "start" and events[-2][0] == "sources" and events[-1][0] == "done"
    snapshot = events[-2][1]["sources"][0]
    assert snapshot["document_id"] == identifier
    assert snapshot["snapshot"]["remaining"] == "70.00"
    answer = "".join(payload["text"] for name, payload in events if name == "token")
    assert "المدفوع 30.00" in answer and "المتبقي 70.00" in answer and "7777" not in answer
    history = api.get(f"/conversations/{events[-1][1]['conversation_id']}", headers=headers).json()
    assert history["messages"][-1]["content"] == answer


def test_tenant_isolation_in_lists_files_reviews_and_conversations(api, login, model):
    first, second, restricted = login(), login("owner@nile.demo"), login("limited@copper.demo")
    result, data = upload(api, first)
    assert result.status_code == 202
    identifier = result.json()["id"]
    for path in (
        f"/documents/{identifier}",
        f"/documents/{identifier}/file",
        f"/review/{identifier}",
    ):
        assert api.get(path, headers=second).status_code == 404
    assert api.get(f"/documents/{identifier}/file", headers=restricted).status_code == 403
    assert api.get("/documents", headers=second).json()["total"] == 0
    duplicate, _ = upload(api, first, data=data)
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["details"][0]["existing_document_id"] == identifier
    assert upload(api, second, data=data)[0].status_code == 202
    assert all(
        option["id"] != str(key("copper/supplier/0"))
        for option in api.get("/suppliers", headers=second, params={"q": "أحمد"}).json()["items"]
    )
    model.chat_steps.append(ModelTurn(text="NOT_FOUND"))
    events = parse_events(api.post("/chat", headers=first, json={"message": "لا توجد بيانات"}))
    path = f"/conversations/{events[0][1]['conversation_id']}"
    assert api.get(path, headers=restricted).status_code == 404
    assert api.get(path, headers=second).status_code == 404


def test_clarification_selection_and_permissions(api, login, model):
    headers = login("limited@copper.demo")
    model.chat_steps.append(call("search_suppliers", name="أحمد"))
    events = parse_events(api.post("/chat", headers=headers, json={"message": "آخر توريدة لأحمد؟"}))
    assert [name for name, _ in events][-2:] == ["clarification", "done"]
    candidates = events[-2][1]["options"]
    assert len(candidates) == 2
    request = {
        "message": candidates[0]["label"],
        "conversation_id": events[0][1]["conversation_id"],
        "selection": {"kind": "supplier", "id": str(key("nile/supplier/0"))},
    }
    assert api.post("/chat", headers=headers, json=request).status_code == 404
    request["selection"]["id"] = candidates[0]["id"]
    model.chat_steps.extend(
        [
            call("get_supplier_summary", supplier_id=candidates[0]["id"]),
            call("get_last_purchase_order", supplier_id=str(uuid4())),
            ModelTurn(text="READY"),
        ]
    )
    confirmed = parse_events(api.post("/chat", headers=headers, json=request))
    assert confirmed[-2][0] == "sources"
    assert "get_supplier_summary" not in [
        entry["name"] for entry in model.chat_prompts[-1].declarations
    ]
    assert all(event[1].get("tool") != "get_supplier_summary" for event in confirmed)
    assert model.chat_prompts[-1].exchanges[0].replies[0]["status"] == "invalid_arguments"


def test_failure_can_be_reprocessed_without_reusing_review_revision(api, login, model):
    headers = login()
    response, _ = upload(api, headers)
    identifier = response.json()["id"]
    path = f"/review/{identifier}"
    failed = api.get(path, headers=headers).json()
    assert failed["status"] == "failed" and failed["manual_entry"]
    model.extraction_steps.append(ModelTurn(text=json.dumps(invoice_payload(total="100.00"))))
    assert api.post(f"/documents/{identifier}/reprocess", headers=headers).status_code == 202
    current = api.get(path, headers=headers).json()
    assert current["status"] == "needs_review" and current["revision"] > failed["revision"]
    response = api.post(
        path + "/reject",
        headers=headers,
        json={"reason": "عينة اختبار", "expected_revision": current["revision"]},
    )
    assert response.status_code == 200 and response.json()["status"] == "rejected"


def test_unsupported_and_oversize_upload(api, login):
    headers = login()
    unsupported, _ = upload(api, headers, data=b"<html>not an invoice</html>")
    assert unsupported.status_code == 415
    too_large, _ = upload(api, headers, data=b"%PDF-" + b"x" * (1024 * 1024))
    assert too_large.status_code == 413
    assert too_large.json()["error"]["code"] == "FILE_TOO_LARGE"


def test_concurrent_same_file_and_approval_are_atomic(api, login, model):
    headers = login()
    model.extraction_steps.append(ModelTurn(text=json.dumps(invoice_payload(total="100.00"))))
    data = b"%PDF-1.7\n" + uuid4().bytes
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: upload(api, headers, data=data)[0], range(2)))
    assert sorted(result.status_code for result in results) == [202, 409]
    identifier = next(result.json()["id"] for result in results if result.status_code == 202)
    review = api.get(f"/review/{identifier}", headers=headers)
    decision = {"expected_revision": review.json()["revision"], "acknowledge": ["DUPLICATE_PO_KEY"]}
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(
            pool.map(
                lambda _: api.post(f"/review/{identifier}/approve", headers=headers, json=decision),
                range(2),
            )
        )
    assert sorted(result.status_code for result in results) == [200, 409]


def test_recovery_finishes_interrupted_job_once(api, login, model):
    headers = login()
    app = api.app
    context = app.state.security.read(headers["Authorization"].split()[1], "recovery-test")
    from io import BytesIO

    pending = app.state.documents.upload(
        context, ("recover.pdf", BytesIO(b"%PDF-1.7\n" + uuid4().bytes))
    )
    with app.state.database.tenant(context.tenant_id) as session:
        document = session.scalar(select(Document).where(Document.id == pending.document.id))
        job = session.scalar(select(ExtractionJob).where(ExtractionJob.id == pending.job_id))
        change_status(document, DocumentStatus.EXTRACTING)
        job.status = "running"
    model.extraction_steps.append(ModelTurn(text=json.dumps(invoice_payload(total="100.00"))))
    app.state.runner.recover_pending_jobs()
    app.state.runner.recover_pending_jobs()
    with app.state.database.tenant(context.tenant_id) as session:
        found = session.scalar(
            select(func.count(ReviewTask.id)).where(ReviewTask.job_id == pending.job_id)
        )
        assert found == 1
    assert (
        api.get(f"/review/{pending.document.id}", headers=headers).json()["status"]
        == "needs_review"
    )


def test_database_guards_reject_cross_tenant_fks_and_audit_mutation(api):
    database = api.app.state.database
    with pytest.raises(IntegrityError):
        with database.system() as session:
            session.add(
                PurchaseOrder(
                    tenant_id=key("copper"),
                    supplier_id=key("nile/supplier/0"),
                    po_number="test-fk",
                    date=date.today(),
                    total=1,
                    paid=0,
                    currency="EGP",
                )
            )
    with pytest.raises(DBAPIError):
        with database.system() as session:
            session.execute(update(AuditLog).values(action="mutation"))
