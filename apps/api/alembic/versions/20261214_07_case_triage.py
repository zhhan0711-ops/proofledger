"""Persist deterministic candidate triage metadata."""
from alembic import op
import sqlalchemy as sa

revision = "20261214_07"
down_revision = "20261203_06"
branch_labels = None
depends_on = None

def upgrade():
    with op.batch_alter_table("case_candidates") as batch:
        batch.add_column(sa.Column("triage_category", sa.String(length=32), nullable=True))
        batch.add_column(sa.Column("triage_reason_codes_json", sa.JSON(), nullable=True))
        batch.add_column(sa.Column("suggested_next_action", sa.Text(), nullable=True))
        batch.add_column(sa.Column("priority_reasons_json", sa.JSON(), nullable=True))
        batch.add_column(sa.Column("evaluated_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("rule_engine_version", sa.String(length=64), nullable=True))
    op.create_index("ix_case_candidates_triage_category", "case_candidates", ["triage_category"])

def downgrade():
    op.drop_index("ix_case_candidates_triage_category", table_name="case_candidates")
    with op.batch_alter_table("case_candidates") as batch:
        batch.drop_column("rule_engine_version")
        batch.drop_column("evaluated_at")
        batch.drop_column("priority_reasons_json")
        batch.drop_column("suggested_next_action")
        batch.drop_column("triage_reason_codes_json")
        batch.drop_column("triage_category")
