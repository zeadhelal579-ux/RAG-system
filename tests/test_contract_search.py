"""Exercise contract indexing, citations, versioning, and authorization through V2."""

import json
from io import BytesIO

import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
from sqlalchemy import select

from app.llm.client import EMBEDDING_DIMENSIONS, FunctionCall, ModelTurn
from app.models import User
from app.rag.indexing import page_passages
from tests.test_api import parse_events


class PaymentEmbedder:
    embedding_model = "test-contract-embeddings"

    def __init__(self):
        self.tasks = []

    def embed(self, texts, task, *, deadline=None):
        self.tasks.append(task)
        return [self.encode(text) for text in texts]

    @staticmethod
    def encode(text):
        payment = any(word in text.casefold() for word in ("payment", "اسدد"))
        return [float(payment), float(not payment), *([0.0] * (EMBEDDING_DIMENSIONS - 2))]


@pytest.fixture
def embedder():
    return PaymentEmbedder()


def pdf(*contents):
    writer = PdfWriter()
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    for lines in contents:
        page = writer.add_blank_page(width=612, height=792)
        page[NameObject("/Resources")] = DictionaryObject(
            {
                NameObject("/Font"): DictionaryObject({NameObject("/F1"): font}),
            }
        )
        stream = DecodedStreamObject()
        instructions = " T* ".join(f"({line}) Tj" for line in lines)
        stream.set_data(f"BT /F1 12 Tf 18 TL 64 710 Td {instructions} ET".encode("ascii"))
        page.replace_contents(stream)
    with BytesIO() as output:
        writer.write(output)
        return output.getvalue()


def upload(api, headers, name, data, replaces=None):
    form = {"document_type": "contract"}
    if replaces:
        form["supersedes_id"] = replaces
    return api.post(
        "/documents", headers=headers, data=form, files={"file": (name, data, "application/pdf")}
    )


def current(api, headers, document):
    response = api.get(f"/documents/{document}", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def ask(api, model, headers, message, choice=None):
    model.chat_steps.append(
        ModelTurn(calls=(FunctionCall("search_documents", {"query": message}),))
    )
    if choice is not None:
        model.chat_steps.append(ModelTurn(text=choice))
    response = api.post("/chat", headers=headers, json={"message": message})
    assert response.status_code == 200, response.text
    return dict(
        (name, payload)
        for name, payload in parse_events(response)
        if name in {"start", "sources", "done", "error"}
    )


def test_arabic_heading_stays_with_its_page():
    passages, section = page_passages(
        "البند 4. شروط السداد\nالسداد خلال ثلاثين يومًا.\n\nالبند 5. التسليم\nالشحن خلال أسبوع.",
        2,
        None,
    )
    assert [item.page for item in passages] == [2, 2]
    assert [item.section for item in passages] == ["البند 4. شروط السداد", "البند 5. التسليم"]
    assert section == "البند 5. التسليم"


def test_search_ranks_exact_codes_and_paraphrases_and_cites_original_page(
    api, model, login, embedder
):
    owner = login()
    code = "CTR-V2-3001"
    data = pdf(
        (f"Supply agreement {code}", "Contract parties and contact"), ("Payment due in 45 days.",)
    )
    response = upload(api, owner, "agreement.pdf", data)
    assert response.status_code == 202, response.text
    document = response.json()["id"]
    assert current(api, owner, document)["status"] == "indexed"
    assert api.get(f"/review/{document}", headers=owner).status_code == 404

    for question in (f"Payment terms under {code}?", "اسدد امتى؟"):
        events = ask(api, model, owner, question, "1")
        [source] = events["sources"]["sources"]
        assert source["document_id"] == document
        assert source["snapshot"]["page"] == 2
        assert source["snapshot"]["passage"] == "Payment due in 45 days."
        rerank = model.chat_prompts[-1]
        assert rerank.declarations == []
        assert json.loads(rerank.history[0][1])["passages"][0]["page"] == 2
    assert embedder.tasks == ["RETRIEVAL_DOCUMENT", "RETRIEVAL_QUERY", "RETRIEVAL_QUERY"]
    assert api.get(f"/documents/{document}/file", headers=owner).content == data

    rejected = ask(api, model, owner, f"Warranty under {code}?", "NOT_FOUND")
    assert "done" in rejected and "sources" not in rejected


def test_only_current_version_can_be_retrieved_and_tenants_are_isolated(api, model, login):
    owner = login()
    outsider = login("owner@nile.demo")
    limited = login("limited@copper.demo")
    code = "CTR-V2-3002"
    initial = upload(api, owner, f"{code}.pdf", pdf((f"{code} Payment due in 20 days.",)))
    assert initial.status_code == 202, initial.text
    old = initial.json()["id"]
    assert api.get(f"/documents/{old}/file", headers=outsider).status_code == 404
    assert api.get(f"/documents/{old}/file", headers=limited).status_code == 403
    denied = upload(api, outsider, "outsider.pdf", pdf(("Unauthorized version",)), old)
    assert denied.status_code == 404
    failed = upload(api, owner, "blank.pdf", pdf(("",)), old)
    assert failed.status_code == 202
    assert current(api, owner, failed.json()["id"])["failure_code"] == "NO_SEARCHABLE_TEXT"
    assert current(api, owner, old)["status"] == "indexed"

    replacement = upload(
        api, owner, "v2-replacement.pdf", pdf((f"{code} Payment due in 60 days.",)), old
    )
    assert replacement.status_code == 202, replacement.text
    new = replacement.json()["id"]
    assert current(api, owner, old)["status"] == "superseded"
    assert current(api, owner, new)["status"] == "indexed"
    assert "sources" not in ask(api, model, outsider, f"Payment terms under {code}?")
    events = ask(api, model, owner, f"Payment terms under {code}?", "1")
    [source] = events["sources"]["sources"]
    assert source["document_id"] == new
    assert "60 days" in source["snapshot"]["passage"]
    assert "20 days" not in model.chat_prompts[-1].history[0][1]
    assert api.get(f"/documents/{old}/file", headers=owner).status_code == 200

    model.chat_steps.extend(
        (
            ModelTurn(calls=(FunctionCall("search_documents", {"query": code}),)),
            ModelTurn(text="UNAVAILABLE"),
        )
    )
    restricted = api.post("/chat", headers=limited, json={"message": code})
    assert not any(name == "sources" for name, _ in parse_events(restricted))
    assert all(entry["name"] != "search_documents" for entry in model.chat_prompts[-2].declarations)


def test_revoked_view_permission_hides_saved_excerpts(api, model, login):
    owner = login()
    code = "CTR-V2-3003"
    response = upload(api, owner, f"{code}.pdf", pdf((f"{code} Payment due in 73 days.",)))
    assert response.status_code == 202
    events = ask(api, model, owner, f"Payment terms under {code}?", "1")
    conversation = events["done"]["conversation_id"]
    database = api.app.state.database
    with database.system() as session:
        user = session.scalar(select(User).where(User.email == "owner@copper.demo"))
        original_permissions = user.permissions
        user.permissions = [key for key in original_permissions if key != "view_documents"]
    try:
        endpoint = f"/conversations/{conversation}"
        detail = api.get(endpoint, headers=owner)
        assert detail.status_code == 200
        message = detail.json()["messages"][-1]
        assert message["sources"] == []
        assert "73 days" not in message["content"]
        model.chat_steps.append(ModelTurn(text="NOT_FOUND"))
        reply = api.post(
            "/chat", headers=owner, json={"conversation_id": conversation, "message": "repeat"}
        )
        assert reply.status_code == 200
        assert all("73 days" not in text for _, text in model.chat_prompts[-1].history)
    finally:
        with database.system() as session:
            user = session.scalar(select(User).where(User.email == "owner@copper.demo"))
            user.permissions = original_permissions
