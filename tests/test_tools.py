"""Exercise order and analytics tools against real tenant-scoped PostgreSQL data."""

from zoneinfo import ZoneInfo

from app.core.contract import Permission
from app.core.tenant import TenantContext
from app.db.session import Database
from app.llm.client import FunctionCall
from app.tools.registry import Registry
from scripts.seed_data import key


def test_analytics_uses_exact_weighted_costs_and_limits_remote_reads(postgres_url):
    db = Database(postgres_url)
    registry = Registry(db, ZoneInfo("Africa/Cairo"), row_limit=2)
    tenant = TenantContext(
        key("nile"),
        key("nile/user/owner"),
        "manager",
        frozenset({Permission.ASK, Permission.ANALYTICS}),
        "tool-test",
    )
    supplier = str(key("nile/supplier/0"))
    try:
        summary = registry.execute(
            tenant, FunctionCall("get_supplier_summary", {"supplier_id": supplier}), None
        )
        assert summary.status == "ok"
        assert summary.data["po_count"] == 3
        assert summary.data["total_purchases"] == "8160.00"
        assert summary.data["total_remaining"] == "4080.00"
        assert summary.data["materials"][0]["avg_unit_price"] == "97.71"

        period = registry.execute(
            tenant,
            FunctionCall(
                "get_purchase_orders",
                {
                    "supplier_id": supplier,
                    "date_from": "2026-08-01",
                    "date_to": "2026-11-30",
                },
            ),
            None,
        )
        assert period.status == "ok" and period.truncated
        assert period.data["count"] == 3 and len(period.sources) == 2

        price = registry.execute(
            tenant,
            FunctionCall(
                "get_price_history",
                {
                    "material": "نحاس أحمر",
                    "months": 36,
                },
            ),
            None,
        )
        assert price.status == "ok"
        assert price.data["series"][0] == {
            "month": "2026-11",
            "supplier_name": "أحمد حسن",
            "avg_unit_price": "102.00",
        }
        filtered = registry.execute(
            tenant, FunctionCall("get_price_history", {"material": "نحاس", "months": 36}), None
        )
        assert filtered.status == "ambiguous" and filtered.candidate_kind == "material"

        cross = registry.execute(
            tenant,
            FunctionCall(
                "get_supplier_summary",
                {"supplier_id": str(key("copper/supplier/0"))},
            ),
            None,
        )
        assert cross.status == "not_found"
    finally:
        db.engine.dispose()
