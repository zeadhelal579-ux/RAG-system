"""Create the frozen V1 schema, including tenant-bound foreign keys."""

from pathlib import Path

from alembic import op

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None

TABLES_IN_REVERSE_DEPENDENCY_ORDER = (
    "purchase_order_items",
    "extracted_fields",
    "review_tasks",
    "messages",
    "purchase_orders",
    "extraction_jobs",
    "documents",
    "conversations",
    "suppliers",
    "materials",
    "users",
    "audit_logs",
    "tenants",
)


def upgrade() -> None:
    source = Path(__file__).with_suffix(".sql")
    for statement in source.read_text(encoding="utf-8").split(";"):
        if statement.strip():
            op.execute(statement)


def downgrade() -> None:
    for table in TABLES_IN_REVERSE_DEPENDENCY_ORDER:
        op.drop_table(table)
