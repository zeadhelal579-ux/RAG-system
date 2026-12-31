"""Build review snapshots and revision-independent field projections."""

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.schemas.review import (
    Duplicate,
    EntityOption,
    ReviewField,
    ReviewItemOut,
    ReviewView,
    Snapshot,
    SupplierChoice,
)
from app.capture.validators import Findings, ValidationContext, validate
from app.core.contract import EDITABLE, HEADER_FIELDS, ITEM_FIELDS
from app.core.text import iso_date
from app.models import Document, ExtractedField, Material, ReviewTask, Supplier
from app.repositories import catalog, purchase_orders

FieldKey = tuple[int | None, str]


@dataclass
class Assessment:
    candidates: list[EntityOption]
    duplicate: Duplicate | None
    findings: Findings


def resolve_catalog_matches(session: Session, snapshot: Snapshot) -> None:
    matches = catalog.search(session, Supplier, snapshot.header.supplier_name or "")
    exact = [match.entity for match in matches if match.exact]
    if len(exact) == 1:
        snapshot.supplier_id = exact[0].id
    for item in snapshot.items:
        hits = catalog.search(session, Material, item.description or "")
        exact = [match.entity for match in hits if match.exact]
        if len(exact) == 1:
            item.material_id = exact[0].id


def assess(session: Session, document: Document, snapshot: Snapshot, today: date) -> Assessment:
    header = snapshot.header
    matches = (
        catalog.search(session, Supplier, header.supplier_name or "")
        if not snapshot.supplier_id
        else []
    )
    exact = [match for match in matches if match.exact]
    candidates = [
        EntityOption(id=match.entity.id, name=match.entity.name) for match in exact or matches
    ]
    material_ids = {item.material_id for item in snapshot.items if item.material_id}
    units = dict(
        session.execute(
            select(Material.id, Material.unit).where(Material.id.in_(material_ids))
        ).all()
    )
    duplicate = None
    issue_date = iso_date(header.invoice_date)
    if snapshot.supplier_id and header.invoice_number and issue_date:
        previous = purchase_orders.find_duplicate(
            session,
            snapshot.supplier_id,
            (header.invoice_number, issue_date, document.id),
        )
        if previous:
            duplicate = Duplicate(purchase_order_id=previous.id, po_number=previous.po_number)
    context = ValidationContext(today, "EGP", bool(candidates), units, duplicate)
    return Assessment(candidates, duplicate, validate(snapshot, context))


def view(
    document: Document, task: ReviewTask, assessment: Assessment, original: dict[FieldKey, str]
) -> ReviewView:
    snapshot = Snapshot.model_validate(task.working_copy)

    def field(key: str, value: str | None, index: int | None = None) -> ReviewField:
        return ReviewField(
            value=value,
            original=original.get((index, key)),
            flags=assessment.findings.fields.get((index, key), []),
        )

    return ReviewView(
        document_id=document.id,
        status=document.status,
        revision=task.revision,
        editable=document.status in EDITABLE,
        manual_entry=task.manual_entry,
        header={key: field(key, getattr(snapshot.header, key)) for key in HEADER_FIELDS},
        supplier=SupplierChoice(id=snapshot.supplier_id, candidates=assessment.candidates),
        items=[
            ReviewItemOut(
                index=index,
                material_id=item.material_id,
                fields={key: field(key, getattr(item, key), index) for key in ITEM_FIELDS},
            )
            for index, item in enumerate(snapshot.items)
        ],
        validation=assessment.findings.summary(),
        duplicate_of=assessment.duplicate,
    )


def original_fields(session: Session, task: ReviewTask) -> dict[FieldKey, str | None]:
    rows = session.scalars(select(ExtractedField).where(ExtractedField.job_id == task.job_id))
    return {(row.item_index, row.field_name): row.extracted_value for row in rows}


def iter_fields(snapshot: Snapshot) -> Iterator[tuple[FieldKey, str | None]]:
    for key in HEADER_FIELDS:
        yield (None, key), getattr(snapshot.header, key)
    for index, item in enumerate(snapshot.items):
        for key in ITEM_FIELDS:
            yield (index, key), getattr(item, key)


def corrections(snapshot: Snapshot, original: dict[FieldKey, str | None]) -> list[dict]:
    current = dict(iter_fields(snapshot))
    return [
        {
            "field_name": key[1],
            "item_index": key[0],
            "from": original.get(key),
            "to": current.get(key),
        }
        for key in dict.fromkeys((*original, *current))
        if original.get(key) != current.get(key)
    ]
