"""Phase C deterministic import links and case candidates."""
from alembic import op
import sqlalchemy as sa

revision = "20261115_02"
down_revision = "20261115_01"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("import_links",
        sa.Column("id", sa.String(64), primary_key=True), sa.Column("source_record_type", sa.String(64), nullable=False), sa.Column("source_record_id", sa.String(64), nullable=False), sa.Column("source_record_version", sa.Integer(), nullable=False), sa.Column("target_record_type", sa.String(64)), sa.Column("target_record_id", sa.String(64)), sa.Column("target_record_version", sa.Integer()), sa.Column("relationship_type", sa.String(64), nullable=False), sa.Column("linkage_method", sa.String(64), nullable=False), sa.Column("linkage_status", sa.String(32), nullable=False), sa.Column("import_batch_id", sa.String(64), sa.ForeignKey("import_batches.id"), nullable=False), sa.Column("audit_metadata_json", sa.JSON(), nullable=False), sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("source_record_type IN ('orders_imported', 'shipment_events_imported', 'customer_messages_imported', 'refund_requests_imported')", name="ck_import_links_source_type"), sa.CheckConstraint("target_record_type IS NULL OR target_record_type = 'orders_imported'", name="ck_import_links_target_type"), sa.CheckConstraint("relationship_type IN ('shipment_for_order', 'message_for_order', 'refund_for_order')", name="ck_import_links_relationship_type"), sa.CheckConstraint("linkage_method IN ('order_reference_exact', 'tracking_number_exact', 'customer_reference_unique', 'none')", name="ck_import_links_method"), sa.CheckConstraint("linkage_status IN ('linked', 'ambiguous', 'unmatched', 'conflicting')", name="ck_import_links_status"))
    op.create_index("ix_import_links_batch", "import_links", ["import_batch_id"])
    op.create_index("ix_import_links_source", "import_links", ["source_record_type", "source_record_id", "source_record_version"])
    op.create_table("case_candidates",
        sa.Column("id", sa.String(64), primary_key=True), sa.Column("refund_request_reference", sa.String(255), nullable=False), sa.Column("refund_request_id", sa.String(64), nullable=False), sa.Column("refund_request_version", sa.Integer(), nullable=False), sa.Column("order_id", sa.String(64), nullable=False), sa.Column("order_version", sa.Integer(), nullable=False), sa.Column("current_evidence_json", sa.JSON(), nullable=False), sa.Column("status", sa.String(16), nullable=False), sa.Column("blocking_reason", sa.Text()), sa.Column("import_batch_id", sa.String(64), sa.ForeignKey("import_batches.id"), nullable=False), sa.Column("data_classification", sa.String(64), nullable=False), sa.Column("created_at", sa.DateTime(), nullable=False), sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.CheckConstraint("status IN ('active', 'blocked', 'superseded')", name="ck_case_candidates_status"), sa.CheckConstraint("data_classification = 'anonymised_or_synthetic_only'", name="ck_case_candidates_classification"))
    op.create_index("uq_case_candidates_active_refund_reference", "case_candidates", ["refund_request_reference"], unique=True, postgresql_where=sa.text("status = 'active'"))
    op.create_index("ix_case_candidates_refund_version", "case_candidates", ["refund_request_id", "refund_request_version"])

def downgrade():
    op.drop_table("case_candidates")
    op.drop_table("import_links")
