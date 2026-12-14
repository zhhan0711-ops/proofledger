"""Returns and eligibility decision foundation."""

from alembic import op
import sqlalchemy as sa

revision = "20261203_06"
down_revision = "20261116_05"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "order_items",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("order_id", sa.Integer(), sa.ForeignKey("orders.id"), nullable=False),
        sa.Column("sku", sa.String(length=120), nullable=False),
        sa.Column("product_name", sa.String(length=255), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_price", sa.Numeric(18, 4), nullable=False),
        sa.Column("purchased_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("final_sale", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("returnable", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("variant_attributes_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.CheckConstraint("quantity > 0", name="ck_order_items_quantity"),
        sa.CheckConstraint("unit_price >= 0", name="ck_order_items_unit_price"),
    )
    op.create_index("ix_order_items_order_sku", "order_items", ["order_id", "sku"])
    op.create_table(
        "return_policies",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("policy_code", sa.String(length=80), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("effective_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("effective_to", sa.DateTime(timezone=True), nullable=True),
        sa.Column("return_window_days", sa.Integer(), nullable=False),
        sa.Column("final_sale_rule", sa.String(length=32), nullable=False, server_default="ineligible"),
        sa.Column("condition_evidence_required", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("exchange_inventory_required", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("inventory_freshness_minutes", sa.Integer(), nullable=False, server_default="60"),
        sa.Column("clauses_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("return_window_days >= 0", name="ck_return_policies_window"),
        sa.CheckConstraint("inventory_freshness_minutes >= 0", name="ck_return_policies_inventory_freshness"),
        sa.UniqueConstraint("policy_code", "version", name="uq_return_policies_code_version"),
    )
    op.create_index("ix_return_policies_selection", "return_policies", ["active", "effective_from", "effective_to"])
    op.create_table(
        "inventory_snapshots",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("sku", sa.String(length=120), nullable=False),
        sa.Column("variant_attributes_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        sa.Column("available_quantity", sa.Integer(), nullable=False),
        sa.Column("reserved_quantity", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("snapshot_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source_reference", sa.String(length=255), nullable=False),
        sa.Column("data_origin", sa.String(length=64), nullable=False, server_default="synthetic_sandbox"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("available_quantity >= 0", name="ck_inventory_snapshots_available"),
        sa.CheckConstraint("reserved_quantity >= 0", name="ck_inventory_snapshots_reserved"),
    )
    op.create_index("ix_inventory_snapshots_sku_at", "inventory_snapshots", ["sku", "snapshot_at"])
    op.create_table(
        "return_exchange_requests",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("case_id", sa.String(length=40), sa.ForeignKey("cases.id"), nullable=False),
        sa.Column("order_item_id", sa.String(length=64), sa.ForeignKey("order_items.id"), nullable=False),
        sa.Column("request_type", sa.String(length=16), nullable=False),
        sa.Column("reason_code", sa.String(length=80), nullable=False),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("requested_quantity", sa.Integer(), nullable=False),
        sa.Column("requested_variant_json", sa.JSON(), nullable=True),
        sa.Column("item_condition_statement", sa.Text(), nullable=True),
        sa.Column("condition_evidence_ids_json", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="open"),
        sa.Column("data_origin", sa.String(length=64), nullable=False, server_default="synthetic_sandbox"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("request_type IN ('return', 'exchange')", name="ck_return_exchange_requests_type"),
        sa.CheckConstraint("status IN ('open', 'under_review', 'closed')", name="ck_return_exchange_requests_status"),
        sa.CheckConstraint("requested_quantity > 0", name="ck_return_exchange_requests_quantity"),
    )
    op.create_index("ix_return_exchange_requests_case", "return_exchange_requests", ["case_id", "requested_at"])
    op.create_table(
        "policy_decision_records",
        sa.Column("id", sa.String(length=64), primary_key=True),
        sa.Column("case_id", sa.String(length=40), sa.ForeignKey("cases.id"), nullable=False),
        sa.Column("request_id", sa.String(length=64), sa.ForeignKey("return_exchange_requests.id"), nullable=False),
        sa.Column("policy_id", sa.String(length=64), sa.ForeignKey("return_policies.id"), nullable=True),
        sa.Column("policy_code", sa.String(length=80), nullable=True),
        sa.Column("policy_version", sa.Integer(), nullable=True),
        sa.Column("policy_selection_basis", sa.String(length=64), nullable=False),
        sa.Column("decision", sa.String(length=32), nullable=False),
        sa.Column("conditions_met_json", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("conditions_missing_json", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("evidence_ids_json", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("clause_results_json", sa.JSON(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("next_action", sa.Text(), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("inventory_snapshot_id", sa.String(length=64), sa.ForeignKey("inventory_snapshots.id"), nullable=True),
        sa.Column("inventory_freshness_json", sa.JSON(), nullable=True),
        sa.Column("engine_version", sa.String(length=32), nullable=False),
        sa.Column("human_confirmation_required", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("human_confirmation_status", sa.String(length=40), nullable=False, server_default="pending_human_confirmation"),
        sa.Column("supersedes_id", sa.String(length=64), sa.ForeignKey("policy_decision_records.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("decision IN ('eligible', 'ineligible', 'manual_review_required', 'insufficient_evidence')", name="ck_policy_decision_records_decision"),
        sa.CheckConstraint("policy_selection_basis = 'policy_effective_at_request_time'", name="ck_policy_decision_records_selection_basis"),
        sa.CheckConstraint("human_confirmation_status IN ('pending_human_confirmation', 'confirmed', 'returned_for_evidence', 'escalated')", name="ck_policy_decision_records_confirmation"),
    )
    op.create_index("ix_policy_decision_records_request_created", "policy_decision_records", ["request_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_policy_decision_records_request_created", table_name="policy_decision_records")
    op.drop_table("policy_decision_records")
    op.drop_index("ix_return_exchange_requests_case", table_name="return_exchange_requests")
    op.drop_table("return_exchange_requests")
    op.drop_index("ix_inventory_snapshots_sku_at", table_name="inventory_snapshots")
    op.drop_table("inventory_snapshots")
    op.drop_index("ix_return_policies_selection", table_name="return_policies")
    op.drop_table("return_policies")
    op.drop_index("ix_order_items_order_sku", table_name="order_items")
    op.drop_table("order_items")
