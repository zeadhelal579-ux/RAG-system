"""Define invoice snapshots, revision-aware review actions and approved order payloads."""

from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.api.schemas.common import FlagCounts, Input, Nonblank
from app.api.schemas.documents import DocumentOut
from app.core.contract import FLAG_SEVERITY, DocumentStatus

MAX_ITEMS = 200
FieldText = Annotated[str, Field(max_length=500, pattern=r"^[^\x00]*$")] | None


class Header(Input):
    supplier_name: FieldText = None
    invoice_number: FieldText = None
    invoice_date: FieldText = None
    currency: FieldText = None
    tax_amount: FieldText = None
    discount_amount: FieldText = None
    total_amount: FieldText = None
    paid_amount: FieldText = None


class Item(Input):
    description: FieldText = None
    quantity: FieldText = None
    unit: FieldText = None
    unit_price: FieldText = None
    line_total: FieldText = None


class ReviewItem(Item):
    material_id: UUID | None = None


class Snapshot(Input):
    header: Header
    supplier_id: UUID | None = None
    items: list[ReviewItem] = Field(max_length=MAX_ITEMS)


class ReviewUpdate(Snapshot):
    expected_revision: int = Field(ge=1, strict=True)


class Decision(Input):
    expected_revision: int = Field(ge=1, strict=True)


class ApproveRequest(Decision):
    acknowledge: list[str] = Field(default_factory=list, max_length=len(FLAG_SEVERITY))

    @field_validator("acknowledge")
    @classmethod
    def require_warning_codes(cls, codes: list[str]) -> list[str]:
        if any(FLAG_SEVERITY.get(code) != "warning" for code in codes):
            raise ValueError("Only warning codes can be acknowledged")
        return codes


class RejectRequest(Decision):
    reason: Nonblank = Field(max_length=500)


class EntityOption(BaseModel):
    id: UUID
    name: str


class SupplierOption(EntityOption):
    aliases: list[str]


class MaterialOption(EntityOption):
    unit: str


class ReviewField(BaseModel):
    value: str | None
    original: str | None
    flags: list[str]


class ReviewItemOut(BaseModel):
    index: int
    material_id: UUID | None
    fields: dict[str, ReviewField]


class SupplierChoice(BaseModel):
    id: UUID | None
    candidates: list[EntityOption]


class Check(BaseModel):
    code: str
    severity: Literal["blocking", "warning"]
    ok: bool


class Validation(FlagCounts):
    checks: list[Check]


class Duplicate(BaseModel):
    purchase_order_id: UUID
    po_number: str


class ReviewView(BaseModel):
    document_id: UUID
    status: DocumentStatus
    revision: int
    editable: bool
    manual_entry: bool
    header: dict[str, ReviewField]
    supplier: SupplierChoice
    items: list[ReviewItemOut]
    validation: Validation
    duplicate_of: Duplicate | None


class OrderItemOut(BaseModel):
    id: UUID
    material: EntityOption
    unit: str
    quantity: str
    unit_price: str
    line_total: str


class PurchaseOrderOut(BaseModel):
    id: UUID
    po_number: str
    date: date
    currency: Literal["EGP"]
    supplier: EntityOption
    tax_amount: str | None
    discount_amount: str | None
    total: str
    paid: str
    remaining: str
    items: list[OrderItemOut]
    source_document_id: UUID | None


class ApproveOut(BaseModel):
    document: DocumentOut
    purchase_order: PurchaseOrderOut
