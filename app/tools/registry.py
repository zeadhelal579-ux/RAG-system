"""Expose only authorized tools and verify each provider call again before querying."""

from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ValidationError

from app.api.schemas.chat import Selection
from app.core.contract import TOOL_PERMISSIONS, Permission
from app.core.tenant import TenantContext
from app.db.session import Database
from app.llm.client import FunctionCall
from app.rag.search import ContractSearch, SearchDocuments
from app.tools import analytics, purchasing
from app.tools.base import INVALID, NOT_FOUND, ToolResult


@dataclass(frozen=True)
class Tool:
    args: type[BaseModel]
    description: str


TOOLS = {
    "search_suppliers": Tool(
        purchasing.SearchSuppliers, "Find a supplier by name or alias, optionally for a material."
    ),
    "get_last_purchase_order": Tool(
        purchasing.LastOrder, "Get the latest supply order and payment amounts."
    ),
    "get_purchase_orders": Tool(
        purchasing.OrderRange, "List a supplier's approved orders for an inclusive date range."
    ),
    "get_supplier_summary": Tool(
        purchasing.SupplierArgs, "Get total purchases, balances and weighted prices for a supplier."
    ),
    "get_price_history": Tool(
        analytics.PriceHistory, "Compare monthly weighted material prices by supplier."
    ),
    "search_documents": Tool(
        SearchDocuments, "Find evidence in company contract text by clause, topic or contract code."
    ),
}


class Registry:
    def __init__(
        self,
        database: Database,
        timezone: ZoneInfo,
        row_limit: int,
        contract_search: ContractSearch | None = None,
    ):
        self.database = database
        self.timezone = timezone
        self.row_limit = row_limit
        self.contract_search = contract_search

    @staticmethod
    def declarations(
        permissions: frozenset[Permission], *, include_documents: bool = False
    ) -> list[dict]:
        return [
            {
                "name": name,
                "description": tool.description,
                "parameters_json_schema": provider_schema(tool.args),
            }
            for name, tool in TOOLS.items()
            if TOOL_PERMISSIONS[name] in permissions
            and (
                name != "search_documents" or (include_documents and Permission.ASK in permissions)
            )
        ]

    def execute(
        self,
        context: TenantContext,
        call: FunctionCall,
        selection: Selection | None,
        *,
        question: str = "",
        deadline: float | None = None,
    ) -> ToolResult:
        if call.name not in TOOLS or TOOL_PERMISSIONS[call.name] not in context.permissions:
            return INVALID
        arguments = dict(call.arguments)
        if (
            selection
            and selection.kind == "supplier"
            and call.name
            in {
                "get_last_purchase_order",
                "get_purchase_orders",
                "get_supplier_summary",
            }
        ):
            arguments["supplier_id"] = str(selection.id)
        try:
            args = TOOLS[call.name].args.model_validate(arguments)
        except ValidationError:
            return INVALID
        if isinstance(args, SearchDocuments):
            if not self.contract_search or Permission.ASK not in context.permissions:
                return INVALID
            sources = self.contract_search.find(
                context, args.query, question or args.query, deadline=deadline
            )
            return ToolResult("ok", sources=sources) if sources else NOT_FOUND
        selected = selection.id if selection and selection.kind == "material" else None
        with self.database.tenant(context.tenant_id) as session:
            match call.name:
                case "search_suppliers":
                    return purchasing.search_suppliers(session, args, selected)
                case "get_last_purchase_order":
                    return purchasing.get_last_purchase_order(session, args, selected)
                case "get_purchase_orders":
                    return purchasing.get_purchase_orders(session, args, self.row_limit)
                case "get_supplier_summary":
                    return analytics.get_supplier_summary(session, args, self.row_limit)
                case "get_price_history":
                    return analytics.get_price_history(
                        session,
                        args,
                        datetime.now(self.timezone).date(),
                        self.row_limit,
                        selected,
                    )
        return INVALID


def provider_schema(arguments: type[BaseModel]) -> dict:
    schema = arguments.model_json_schema()
    schema.pop("title", None)
    for field in schema["properties"].values():
        field.pop("title", None)
        field.pop("format", None)
    return schema
