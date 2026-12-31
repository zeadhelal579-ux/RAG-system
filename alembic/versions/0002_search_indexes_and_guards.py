"""Enable indexed fuzzy matching and enforce append-only audit history."""

from alembic import op

revision = "0002_search_indexes_and_guards"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    for table in ("suppliers", "materials"):
        op.execute(
            f"CREATE INDEX ix_{table}_search_trgm ON {table} USING gin (search_text gin_trgm_ops)"
        )
    op.execute("""
        CREATE FUNCTION reject_audit_mutation() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'Audit records are append-only';
        END;
        $$
    """)
    op.execute("""
        CREATE TRIGGER audit_logs_block_mutation
        BEFORE UPDATE OR DELETE OR TRUNCATE ON audit_logs
        FOR EACH STATEMENT EXECUTE FUNCTION reject_audit_mutation()
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER audit_logs_block_mutation ON audit_logs")
    op.execute("DROP FUNCTION reject_audit_mutation()")
    op.drop_index("ix_materials_search_trgm", table_name="materials")
    op.drop_index("ix_suppliers_search_trgm", table_name="suppliers")
