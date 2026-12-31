"""Store searchable contract versions and page-level passages."""

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0003_contract_search"
down_revision = "0002_search_indexes_and_guards"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint(op.f("ck_documents_type"), "documents", type_="check")
    op.drop_constraint(op.f("ck_documents_status"), "documents", type_="check")
    op.drop_constraint(op.f("ck_documents_failure_code"), "documents", type_="check")
    op.add_column("documents", sa.Column("supersedes_id", sa.Uuid()))
    op.create_foreign_key(
        "fk_supersedes_id_documents",
        "documents",
        "documents",
        ["tenant_id", "supersedes_id"],
        ["tenant_id", "id"],
        ondelete="RESTRICT",
    )
    op.create_check_constraint("type", "documents", "type IN ('purchase_invoice','contract')")
    op.create_check_constraint(
        "supersedes",
        "documents",
        "supersedes_id IS NULL OR (type = 'contract' AND supersedes_id <> id)",
    )
    op.create_check_constraint(
        "type_status",
        "documents",
        "(type = 'purchase_invoice' AND status NOT IN ('indexed','superseded')) OR "
        "(type = 'contract' AND status IN ('uploaded','extracting','indexed','superseded','failed') "
        "AND content_type = 'application/pdf')",
    )
    op.create_check_constraint(
        "status",
        "documents",
        "status IN ('uploaded','extracting','needs_review','approved','rejected','failed',"
        "'indexed','superseded')",
    )
    op.create_check_constraint(
        "failure_code",
        "documents",
        "(failure_code IS NULL OR failure_code IN ('LLM_UNAVAILABLE','INVALID_MODEL_OUTPUT',"
        "'INTERNAL_ERROR','NO_SEARCHABLE_TEXT','CONTRACT_VERSION_CONFLICT')) "
        "AND ((status = 'failed') = (failure_code IS NOT NULL))",
    )
    op.create_index(
        "ux_documents_contract_successor",
        "documents",
        ["tenant_id", "supersedes_id"],
        unique=True,
        postgresql_where=sa.text(
            "supersedes_id IS NOT NULL AND status IN ('indexed','superseded')"
        ),
    )
    op.create_table(
        "document_chunks",
        sa.Column("id", sa.Uuid(), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("page", sa.Integer(), nullable=False),
        sa.Column("section", sa.Text()),
        sa.Column("passage", sa.Text(), nullable=False),
        sa.Column("search_context", sa.Text(), nullable=False),
        sa.Column("embedding_model", sa.Text()),
        sa.Column("embedding", postgresql.ARRAY(sa.Float())),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["tenant_id", "document_id"],
            ["documents.tenant_id", "documents.id"],
            name="fk_document_id_documents",
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("tenant_id", "id"),
        sa.UniqueConstraint("tenant_id", "document_id", "position"),
        sa.CheckConstraint("page > 0 AND position >= 0", name="position"),
        sa.CheckConstraint(
            "(embedding IS NULL AND embedding_model IS NULL) OR "
            "(embedding_model IS NOT NULL AND cardinality(embedding) = 768 "
            "AND embedding IS NOT NULL)",
            name="embedding",
        ),
    )


def downgrade() -> None:
    op.execute("""
        DO $$ BEGIN
          IF EXISTS (SELECT 1 FROM documents WHERE type = 'contract') THEN
            RAISE EXCEPTION 'Downgrade requires a database without V2 contract records';
          END IF;
        END $$
    """)
    op.drop_table("document_chunks")
    op.drop_index("ux_documents_contract_successor", table_name="documents")
    for name in ("type", "type_status", "status", "failure_code", "supersedes"):
        op.drop_constraint(op.f(f"ck_documents_{name}"), "documents", type_="check")
    op.drop_constraint("fk_supersedes_id_documents", "documents", type_="foreignkey")
    op.drop_column("documents", "supersedes_id")
    op.create_check_constraint("type", "documents", "type = 'purchase_invoice'")
    op.create_check_constraint(
        "status",
        "documents",
        "status IN ('uploaded','extracting','needs_review','approved','rejected','failed')",
    )
    op.create_check_constraint(
        "failure_code",
        "documents",
        "(failure_code IS NULL OR failure_code IN ('LLM_UNAVAILABLE','INVALID_MODEL_OUTPUT',"
        "'INTERNAL_ERROR')) AND ((status = 'failed') = (failure_code IS NOT NULL))",
    )
