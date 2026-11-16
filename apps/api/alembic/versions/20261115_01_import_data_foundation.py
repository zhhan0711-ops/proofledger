"""Phase A import data foundation with PostgreSQL partial unique indexes."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect

revision = "20261115_01"
down_revision = "20261115_00"
branch_labels = None
depends_on = None

def _version_columns():
    return [
        sa.Column("record_version", sa.Integer(), nullable=False),
        sa.Column("version_status", sa.String(16), nullable=False),
        sa.Column("normalized_content_hash", sa.String(64), nullable=False),
        sa.Column("source_import_row_id", sa.String(64), sa.ForeignKey("import_rows.id"), nullable=False),
        sa.Column("data_classification", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("superseded_at", sa.DateTime(), nullable=True),
    ]

def upgrade():
    # Recovery path for a local development volume where the former FastAPI
    # lifespan called metadata.create_all before Alembic owned this schema.
    # Only adopt the migration when every Phase A table already exists.
    existing = inspect(op.get_bind())
    phase_a_tables = {"import_batches", "import_rows", "orders_imported", "shipment_events_imported", "customer_messages_imported", "refund_requests_imported", "import_audit_logs"}
    if all(existing.has_table(table) for table in phase_a_tables):
        return
    op.create_table("import_batches",
        sa.Column("id", sa.String(64), primary_key=True), sa.Column("data_type", sa.String(32), nullable=False), sa.Column("original_filename", sa.String(512), nullable=False), sa.Column("sha256", sa.String(64), nullable=False), sa.Column("idempotency_key", sa.String(255)), sa.Column("status", sa.String(32), nullable=False),
        sa.Column("total_rows", sa.Integer(), nullable=False, server_default="0"), sa.Column("valid_rows", sa.Integer(), nullable=False, server_default="0"), sa.Column("warning_rows", sa.Integer(), nullable=False, server_default="0"), sa.Column("rejected_rows", sa.Integer(), nullable=False, server_default="0"), sa.Column("duplicate_rows", sa.Integer(), nullable=False, server_default="0"), sa.Column("unmatched_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("schema_version", sa.String(32), nullable=False), sa.Column("column_mapping_json", sa.JSON()), sa.Column("error_report_json", sa.JSON()), sa.Column("data_classification", sa.String(64), nullable=False), sa.Column("created_by", sa.String(128), nullable=False), sa.Column("created_at", sa.DateTime(), nullable=False), sa.Column("completed_at", sa.DateTime()),
        sa.CheckConstraint("data_type IN ('orders', 'shipment_events', 'customer_messages', 'refund_requests')", name="ck_import_batches_data_type"), sa.CheckConstraint("status IN ('uploaded', 'validating', 'preview_ready', 'imported', 'imported_with_errors', 'rejected', 'failed')", name="ck_import_batches_status"), sa.CheckConstraint("data_classification = 'anonymised_or_synthetic_only'", name="ck_import_batches_classification"), sa.CheckConstraint("total_rows >= 0 AND valid_rows >= 0 AND warning_rows >= 0 AND rejected_rows >= 0 AND duplicate_rows >= 0 AND unmatched_rows >= 0", name="ck_import_batches_counts"))
    op.create_index("uq_import_batches_successful_type_sha256", "import_batches", ["data_type", "sha256"], unique=True, postgresql_where=sa.text("status IN ('imported', 'imported_with_errors')"))
    op.create_index("uq_import_batches_successful_type_idempotency_key", "import_batches", ["data_type", "idempotency_key"], unique=True, postgresql_where=sa.text("idempotency_key IS NOT NULL AND status IN ('imported', 'imported_with_errors')"))
    op.create_table("import_rows", sa.Column("id", sa.String(64), primary_key=True), sa.Column("import_batch_id", sa.String(64), sa.ForeignKey("import_batches.id"), nullable=False), sa.Column("source_row_number", sa.Integer(), nullable=False), sa.Column("row_status", sa.String(32), nullable=False), sa.Column("source_hash", sa.String(64), nullable=False), sa.Column("normalized_content_hash", sa.String(64)), sa.Column("duplicate_of_row_id", sa.String(64), sa.ForeignKey("import_rows.id")), sa.Column("raw_row_json", sa.JSON(), nullable=False), sa.Column("normalized_row_json", sa.JSON()), sa.Column("validation_errors_json", sa.JSON()), sa.Column("validation_warnings_json", sa.JSON()), sa.Column("dedupe_key", sa.String(512)), sa.Column("imported_record_type", sa.String(64)), sa.Column("imported_record_id", sa.String(64)), sa.Column("created_at", sa.DateTime(), nullable=False), sa.CheckConstraint("row_status IN ('pending', 'valid', 'warning', 'rejected', 'duplicate', 'imported')", name="ck_import_rows_status"), sa.CheckConstraint("source_row_number >= 2", name="ck_import_rows_source_row_number"))
    op.create_index("uq_import_rows_batch_source_row", "import_rows", ["import_batch_id", "source_row_number"], unique=True)
    op.create_index("ix_import_rows_batch_status", "import_rows", ["import_batch_id", "row_status"])
    op.create_index("ix_import_rows_batch_source_hash", "import_rows", ["import_batch_id", "source_hash"])
    for table, ref, extras, checks in [
        ("orders_imported", "order_reference", [sa.Column("order_reference",sa.String(255),nullable=False),sa.Column("customer_reference",sa.String(255)),sa.Column("order_created_at",sa.DateTime(),nullable=False),sa.Column("amount",sa.Numeric(18,4),nullable=False),sa.Column("currency",sa.String(3),nullable=False),sa.Column("fulfillment_status",sa.String(32),nullable=False),sa.Column("shipping_address_json",sa.JSON()),sa.Column("tracking_number",sa.String(255)),sa.Column("carrier",sa.String(255)),sa.Column("merchant_reference",sa.String(255))], ["amount > 0", "length(currency) = 3 AND currency = upper(currency)", "fulfillment_status IN ('unfulfilled','fulfilled','partially_fulfilled','cancelled')"]),
        ("shipment_events_imported", "event_reference", [sa.Column("event_reference",sa.String(255),nullable=False),sa.Column("order_reference",sa.String(255)),sa.Column("tracking_number",sa.String(255)),sa.Column("carrier",sa.String(255),nullable=False),sa.Column("event_type",sa.String(64),nullable=False),sa.Column("occurred_at",sa.DateTime(),nullable=False),sa.Column("event_location",sa.String(512)),sa.Column("gps_latitude",sa.Numeric(9,6)),sa.Column("gps_longitude",sa.Numeric(9,6)),sa.Column("delivery_proof_reference",sa.String(255)),sa.Column("event_notes",sa.Text())], ["order_reference IS NOT NULL OR tracking_number IS NOT NULL", "event_type IN ('label_created','picked_up','in_transit','out_for_delivery','delivered','exception','returned')", "(gps_latitude IS NULL AND gps_longitude IS NULL) OR (gps_latitude IS NOT NULL AND gps_longitude IS NOT NULL)", "gps_latitude IS NULL OR gps_latitude BETWEEN -90 AND 90", "gps_longitude IS NULL OR gps_longitude BETWEEN -180 AND 180"]),
        ("customer_messages_imported", "message_reference", [sa.Column("message_reference",sa.String(255),nullable=False),sa.Column("order_reference",sa.String(255)),sa.Column("customer_reference",sa.String(255)),sa.Column("sent_at",sa.DateTime(),nullable=False),sa.Column("direction",sa.String(16),nullable=False),sa.Column("channel",sa.String(32),nullable=False),sa.Column("message_text",sa.Text(),nullable=False),sa.Column("message_category",sa.String(64))], ["order_reference IS NOT NULL OR customer_reference IS NOT NULL", "direction IN ('inbound','outbound')", "channel IN ('email','chat','marketplace_message','other')", "length(message_text) <= 5000"]),
        ("refund_requests_imported", "refund_request_reference", [sa.Column("refund_request_reference",sa.String(255),nullable=False),sa.Column("order_reference",sa.String(255),nullable=False),sa.Column("requested_at",sa.DateTime(),nullable=False),sa.Column("reason_code",sa.String(64),nullable=False),sa.Column("requested_amount",sa.Numeric(18,4),nullable=False),sa.Column("currency",sa.String(3),nullable=False),sa.Column("request_status",sa.String(32),nullable=False),sa.Column("customer_statement",sa.Text())], ["requested_amount > 0", "length(currency) = 3 AND currency = upper(currency)", "reason_code = 'item_not_received'", "request_status IN ('open','under_review','resolved','withdrawn')"]),
    ]:
        op.create_table(table, sa.Column("id",sa.String(64),primary_key=True), *extras, *_version_columns(), sa.CheckConstraint("version_status IN ('active','superseded')",name=f"ck_{table}_version_status"), sa.CheckConstraint("record_version >= 1",name=f"ck_{table}_record_version"), sa.CheckConstraint("data_classification = 'anonymised_or_synthetic_only'",name=f"ck_{table}_classification"), *[sa.CheckConstraint(c, name=f"ck_{table}_{i}") for i,c in enumerate(checks)])
        op.create_index(f"uq_{table}_active_reference", table, [ref], unique=True, postgresql_where=sa.text("version_status = 'active'"))
        op.create_index(f"ix_{table}_reference_version", table, [ref,"record_version"])
        op.create_index(f"ix_{table}_content_hash", table, [ref,"normalized_content_hash"])
    op.create_table("import_audit_logs", sa.Column("id",sa.Integer(),primary_key=True,autoincrement=True),sa.Column("import_batch_id",sa.String(64),sa.ForeignKey("import_batches.id"),nullable=False),sa.Column("actor_type",sa.String(40),nullable=False),sa.Column("actor_id",sa.String(120),nullable=False),sa.Column("action",sa.String(100),nullable=False),sa.Column("payload_json",sa.JSON(),nullable=False),sa.Column("created_at",sa.DateTime(),nullable=False))
    op.create_index("ix_import_audit_logs_batch", "import_audit_logs", ["import_batch_id"])

def downgrade():
    op.drop_table("import_audit_logs")
    for table in ["refund_requests_imported", "customer_messages_imported", "shipment_events_imported", "orders_imported"]: op.drop_table(table)
    op.drop_table("import_rows")
    op.drop_table("import_batches")
