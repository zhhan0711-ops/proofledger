"""Store all persisted timestamps as timezone-aware UTC values."""

from alembic import op
import sqlalchemy as sa


revision = "20261116_05"
down_revision = "20261116_04"
branch_labels = None
depends_on = None


TIMESTAMP_COLUMNS = {
    "cases": ("created_at",),
    "evidence": ("occurred_at",),
    "evidence_events": ("occurred_at",),
    "audit_logs": ("created_at",),
    "agent_analyses": ("created_at",),
    "agent_tool_traces": ("created_at",),
    "case_reviews": ("created_at",),
    "case_briefs": ("confirmed_at", "created_at"),
    "import_batches": ("created_at", "completed_at"),
    "import_rows": ("created_at",),
    "orders_imported": ("order_created_at", "created_at", "superseded_at"),
    "shipment_events_imported": ("occurred_at", "created_at", "superseded_at"),
    "customer_messages_imported": ("sent_at", "created_at", "superseded_at"),
    "refund_requests_imported": ("requested_at", "created_at", "superseded_at"),
    "import_audit_logs": ("created_at",),
    "import_links": ("created_at",),
    "case_candidates": ("created_at", "updated_at"),
    "candidate_scores": ("created_at",),
}


def _is_timezone_aware(column: dict) -> bool:
    return bool(getattr(column["type"], "timezone", False))


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    for table, columns in TIMESTAMP_COLUMNS.items():
        known = {column["name"]: column for column in inspector.get_columns(table)}
        for column in columns:
            # Historical timestamp-without-time-zone values are UTC by product
            # convention. Preserve the instant while converting their type.
            if not _is_timezone_aware(known[column]):
                op.execute(
                    f'ALTER TABLE "{table}" ALTER COLUMN "{column}" '
                    f'TYPE TIMESTAMP WITH TIME ZONE USING "{column}" AT TIME ZONE \'UTC\''
                )


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    for table, columns in TIMESTAMP_COLUMNS.items():
        known = {column["name"]: column for column in inspector.get_columns(table)}
        for column in columns:
            if _is_timezone_aware(known[column]):
                op.execute(
                    f'ALTER TABLE "{table}" ALTER COLUMN "{column}" '
                    f'TYPE TIMESTAMP WITHOUT TIME ZONE USING "{column}" AT TIME ZONE \'UTC\''
                )
