"""Define the model-visible invoice schema without catalogue identifiers or tools."""

from pydantic import Field

from app.api.schemas.review import MAX_ITEMS, Header, Item


class RawInvoice(Header):
    items: list[Item] = Field(max_length=MAX_ITEMS)


def invoice_response_schema() -> dict:
    schema = RawInvoice.model_json_schema()
    # Gemini expands bounded arrays into its grammar. RawInvoice enforces the limit locally.
    del schema["properties"]["items"]["maxItems"]
    return schema
