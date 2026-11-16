"""Phase E imported-data tools, traceability, and safe analysis lifecycle."""
from alembic import op
import sqlalchemy as sa

revision = "20261116_04"
down_revision = "20261116_03"
branch_labels = None
depends_on = None

def upgrade():
    # Baseline migration uses current legacy metadata for fresh databases,
    # while existing Docker volumes need the additive column explicitly.
    columns = {item["name"] for item in sa.inspect(op.get_bind()).get_columns("agent_analyses")}
    if "status" not in columns:
        op.add_column("agent_analyses", sa.Column("status", sa.String(20), nullable=False, server_default="completed"))
    op.create_table(
        "agent_tool_traces",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("case_id", sa.String(40), sa.ForeignKey("cases.id"), nullable=False),
        sa.Column("analysis_id", sa.Integer(), sa.ForeignKey("agent_analyses.id"), nullable=False),
        sa.Column("tool_name", sa.String(64), nullable=False),
        sa.Column("input_scope_json", sa.JSON(), nullable=False),
        sa.Column("returned_imported_records_json", sa.JSON(), nullable=False),
        sa.Column("returned_evidence_ids_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("tool_name IN ('search_order', 'get_shipment_timeline', 'get_customer_messages', 'lookup_refund_policy', 'calculate_evidence_completeness')", name="ck_tool_traces_name"),
    )
    op.create_index("ix_agent_tool_traces_case_id", "agent_tool_traces", ["case_id"])
    op.create_index("ix_agent_tool_traces_analysis_id", "agent_tool_traces", ["analysis_id"])

def downgrade():
    op.drop_table("agent_tool_traces")
    # Keep the baseline-compatible column on downgrade; it is harmless and
    # may have been created by the current baseline metadata.
