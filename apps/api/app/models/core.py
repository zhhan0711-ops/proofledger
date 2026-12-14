from datetime import datetime
from decimal import Decimal
from sqlalchemy import CheckConstraint, DateTime, Float, ForeignKey, Index, Integer, JSON, Numeric, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from ..database import Base
from ..time_utils import utc_now

class Case(Base):
    __tablename__ = "cases"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    title: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(40), default="evidence_ready")
    dispute_type: Mapped[str] = mapped_column(String(80), default="item_not_received")
    claimant_statement: Mapped[str] = mapped_column(Text)
    data_origin: Mapped[str] = mapped_column(String(40), default="sample_sandbox")
    candidate_id: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    imported_data_snapshot_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    order: Mapped["Order"] = relationship(back_populates="case", uselist=False, cascade="all, delete-orphan")
    evidence: Mapped[list["Evidence"]] = relationship(back_populates="case", cascade="all, delete-orphan")
    audit_logs: Mapped[list["AuditLog"]] = relationship(back_populates="case", cascade="all, delete-orphan")

class Order(Base):
    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id"), unique=True)
    sandbox_order_ref: Mapped[str] = mapped_column(String(80), unique=True)
    item_description: Mapped[str] = mapped_column(String(255))
    # Monetary values are decimal, including the legacy/manual Case order.
    # GPS coordinates below remain floating-point values by design.
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 4))
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    shipping_address: Mapped[str] = mapped_column(Text)
    fulfillment_status: Mapped[str] = mapped_column(String(80))
    case: Mapped[Case] = relationship(back_populates="order")
    items: Mapped[list["OrderItem"]] = relationship(back_populates="order", cascade="all, delete-orphan")


class OrderItem(Base):
    __tablename__ = "order_items"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_order_items_quantity"),
        CheckConstraint("unit_price >= 0", name="ck_order_items_unit_price"),
        Index("ix_order_items_order_sku", "order_id", "sku"),
    )
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), nullable=False, index=True)
    sku: Mapped[str] = mapped_column(String(120), nullable=False)
    product_name: Mapped[str] = mapped_column(String(255), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    purchased_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    final_sale: Mapped[bool] = mapped_column(default=False, nullable=False)
    returnable: Mapped[bool] = mapped_column(default=True, nullable=False)
    variant_attributes_json: Mapped[dict] = mapped_column(JSON, default=dict)
    order: Mapped[Order] = relationship(back_populates="items")


class ReturnPolicy(Base):
    __tablename__ = "return_policies"
    __table_args__ = (
        CheckConstraint("return_window_days >= 0", name="ck_return_policies_window"),
        CheckConstraint("inventory_freshness_minutes >= 0", name="ck_return_policies_inventory_freshness"),
        Index("ix_return_policies_selection", "active", "effective_from", "effective_to"),
        Index("uq_return_policies_code_version", "policy_code", "version", unique=True),
    )
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    policy_code: Mapped[str] = mapped_column(String(80), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    effective_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    return_window_days: Mapped[int] = mapped_column(Integer, nullable=False)
    final_sale_rule: Mapped[str] = mapped_column(String(32), default="ineligible", nullable=False)
    condition_evidence_required: Mapped[bool] = mapped_column(default=True, nullable=False)
    exchange_inventory_required: Mapped[bool] = mapped_column(default=True, nullable=False)
    inventory_freshness_minutes: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    clauses_json: Mapped[dict] = mapped_column(JSON, default=dict)
    active: Mapped[bool] = mapped_column(default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class InventorySnapshot(Base):
    __tablename__ = "inventory_snapshots"
    __table_args__ = (
        CheckConstraint("available_quantity >= 0", name="ck_inventory_snapshots_available"),
        CheckConstraint("reserved_quantity >= 0", name="ck_inventory_snapshots_reserved"),
        Index("ix_inventory_snapshots_sku_at", "sku", "snapshot_at"),
    )
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    sku: Mapped[str] = mapped_column(String(120), nullable=False)
    variant_attributes_json: Mapped[dict] = mapped_column(JSON, default=dict)
    available_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    reserved_quantity: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    snapshot_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    source_reference: Mapped[str] = mapped_column(String(255), nullable=False)
    data_origin: Mapped[str] = mapped_column(String(64), default="synthetic_sandbox", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class ReturnExchangeRequest(Base):
    __tablename__ = "return_exchange_requests"
    __table_args__ = (
        CheckConstraint("request_type IN ('return', 'exchange')", name="ck_return_exchange_requests_type"),
        CheckConstraint("status IN ('open', 'under_review', 'closed')", name="ck_return_exchange_requests_status"),
        CheckConstraint("requested_quantity > 0", name="ck_return_exchange_requests_quantity"),
        Index("ix_return_exchange_requests_case", "case_id", "requested_at"),
    )
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id"), nullable=False, index=True)
    order_item_id: Mapped[str] = mapped_column(ForeignKey("order_items.id"), nullable=False, index=True)
    request_type: Mapped[str] = mapped_column(String(16), nullable=False)
    reason_code: Mapped[str] = mapped_column(String(80), nullable=False)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    requested_quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    requested_variant_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    item_condition_statement: Mapped[str | None] = mapped_column(Text, nullable=True)
    condition_evidence_ids_json: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(32), default="open", nullable=False)
    data_origin: Mapped[str] = mapped_column(String(64), default="synthetic_sandbox", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class PolicyDecisionRecord(Base):
    __tablename__ = "policy_decision_records"
    __table_args__ = (
        CheckConstraint("decision IN ('eligible', 'ineligible', 'manual_review_required', 'insufficient_evidence')", name="ck_policy_decision_records_decision"),
        CheckConstraint("policy_selection_basis = 'policy_effective_at_request_time'", name="ck_policy_decision_records_selection_basis"),
        CheckConstraint("human_confirmation_status IN ('pending_human_confirmation', 'confirmed', 'returned_for_evidence', 'escalated')", name="ck_policy_decision_records_confirmation"),
        Index("ix_policy_decision_records_request_created", "request_id", "created_at"),
    )
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id"), nullable=False, index=True)
    request_id: Mapped[str] = mapped_column(ForeignKey("return_exchange_requests.id"), nullable=False, index=True)
    policy_id: Mapped[str | None] = mapped_column(ForeignKey("return_policies.id"), nullable=True)
    policy_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    policy_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    policy_selection_basis: Mapped[str] = mapped_column(String(64), default="policy_effective_at_request_time", nullable=False)
    decision: Mapped[str] = mapped_column(String(32), nullable=False)
    conditions_met_json: Mapped[list] = mapped_column(JSON, default=list)
    conditions_missing_json: Mapped[list] = mapped_column(JSON, default=list)
    evidence_ids_json: Mapped[list] = mapped_column(JSON, default=list)
    clause_results_json: Mapped[list] = mapped_column(JSON, default=list)
    next_action: Mapped[str] = mapped_column(Text, nullable=False)
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    inventory_snapshot_id: Mapped[str | None] = mapped_column(ForeignKey("inventory_snapshots.id"), nullable=True)
    inventory_freshness_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    engine_version: Mapped[str] = mapped_column(String(32), nullable=False)
    human_confirmation_required: Mapped[bool] = mapped_column(default=True, nullable=False)
    human_confirmation_status: Mapped[str] = mapped_column(String(40), default="pending_human_confirmation", nullable=False)
    supersedes_id: Mapped[str | None] = mapped_column(ForeignKey("policy_decision_records.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

class Evidence(Base):
    __tablename__ = "evidence"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id"), index=True)
    type: Mapped[str] = mapped_column(String(80))
    source: Mapped[str] = mapped_column(String(120))
    title: Mapped[str] = mapped_column(String(255))
    summary: Mapped[str] = mapped_column(Text)
    occurred_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    reliability: Mapped[str] = mapped_column(String(20), default="medium")
    content_json: Mapped[dict] = mapped_column(JSON, default=dict)
    case: Mapped[Case] = relationship(back_populates="evidence")

class EvidenceEvent(Base):
    __tablename__ = "evidence_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    evidence_id: Mapped[str] = mapped_column(ForeignKey("evidence.id"), index=True)
    event_type: Mapped[str] = mapped_column(String(80))
    occurred_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    details_json: Mapped[dict] = mapped_column(JSON, default=dict)

class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id"), index=True)
    actor_type: Mapped[str] = mapped_column(String(40))
    actor_id: Mapped[str] = mapped_column(String(120))
    action: Mapped[str] = mapped_column(String(100))
    payload_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    case: Mapped[Case] = relationship(back_populates="audit_logs")

class AgentAnalysis(Base):
    __tablename__ = "agent_analyses"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    provider: Mapped[str] = mapped_column(String(40))
    model: Mapped[str] = mapped_column(String(120))
    schema_version: Mapped[str] = mapped_column(String(20), default="1.0")
    status: Mapped[str] = mapped_column(String(20), default="completed", nullable=False)
    result_json: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

class AgentToolTrace(Base):
    __tablename__ = "agent_tool_traces"
    __table_args__ = (
        CheckConstraint("tool_name IN ('search_order', 'get_shipment_timeline', 'get_customer_messages', 'lookup_refund_policy', 'calculate_evidence_completeness')", name="ck_tool_traces_name"),
    )
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id"), nullable=False, index=True)
    analysis_id: Mapped[int] = mapped_column(ForeignKey("agent_analyses.id"), nullable=False, index=True)
    tool_name: Mapped[str] = mapped_column(String(64), nullable=False)
    input_scope_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    returned_imported_records_json: Mapped[list] = mapped_column(JSON, default=list)
    returned_evidence_ids_json: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

class CaseReview(Base):
    __tablename__ = "case_reviews"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id"), index=True)
    analysis_id: Mapped[int] = mapped_column(ForeignKey("agent_analyses.id"))
    reviewer_id: Mapped[str] = mapped_column(String(120))
    decision: Mapped[str] = mapped_column(String(40))
    notes: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

class CaseBrief(Base):
    __tablename__ = "case_briefs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id"), index=True)
    review_id: Mapped[int] = mapped_column(ForeignKey("case_reviews.id"), unique=True)
    analysis_id: Mapped[int] = mapped_column(ForeignKey("agent_analyses.id"))
    version: Mapped[int] = mapped_column(Integer)
    snapshot_json: Mapped[dict] = mapped_column(JSON)
    confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class ImportBatch(Base):
    __tablename__ = "import_batches"
    __table_args__ = (
        CheckConstraint("data_type IN ('orders', 'shipment_events', 'customer_messages', 'refund_requests')", name="ck_import_batches_data_type"),
        CheckConstraint("status IN ('uploaded', 'validating', 'preview_ready', 'imported', 'imported_with_errors', 'rejected', 'failed')", name="ck_import_batches_status"),
        CheckConstraint("data_classification = 'anonymised_or_synthetic_only'", name="ck_import_batches_classification"),
        CheckConstraint("total_rows >= 0 AND valid_rows >= 0 AND warning_rows >= 0 AND rejected_rows >= 0 AND duplicate_rows >= 0 AND unmatched_rows >= 0", name="ck_import_batches_counts"),
        Index("uq_import_batches_successful_type_sha256", "data_type", "sha256", unique=True,
              postgresql_where=text("status IN ('imported', 'imported_with_errors')"), sqlite_where=text("status IN ('imported', 'imported_with_errors')")),
        Index("uq_import_batches_successful_type_idempotency_key", "data_type", "idempotency_key", unique=True,
              postgresql_where=text("idempotency_key IS NOT NULL AND status IN ('imported', 'imported_with_errors')"), sqlite_where=text("idempotency_key IS NOT NULL AND status IN ('imported', 'imported_with_errors')")),
    )
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    data_type: Mapped[str] = mapped_column(String(32), nullable=False)
    original_filename: Mapped[str] = mapped_column(String(512), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    idempotency_key: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    total_rows: Mapped[int] = mapped_column(Integer, default=0)
    valid_rows: Mapped[int] = mapped_column(Integer, default=0)
    warning_rows: Mapped[int] = mapped_column(Integer, default=0)
    rejected_rows: Mapped[int] = mapped_column(Integer, default=0)
    duplicate_rows: Mapped[int] = mapped_column(Integer, default=0)
    unmatched_rows: Mapped[int] = mapped_column(Integer, default=0)
    schema_version: Mapped[str] = mapped_column(String(32), default="1.0")
    column_mapping_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error_report_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    data_classification: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[str] = mapped_column(String(128), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ImportRow(Base):
    __tablename__ = "import_rows"
    __table_args__ = (
        CheckConstraint("row_status IN ('pending', 'valid', 'warning', 'rejected', 'duplicate', 'imported')", name="ck_import_rows_status"),
        CheckConstraint("source_row_number >= 2", name="ck_import_rows_source_row_number"),
        Index("uq_import_rows_batch_source_row", "import_batch_id", "source_row_number", unique=True),
        Index("ix_import_rows_batch_status", "import_batch_id", "row_status"),
        Index("ix_import_rows_batch_source_hash", "import_batch_id", "source_hash"),
    )
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    import_batch_id: Mapped[str] = mapped_column(ForeignKey("import_batches.id"), nullable=False)
    source_row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    row_status: Mapped[str] = mapped_column(String(32), nullable=False)
    source_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    normalized_content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    duplicate_of_row_id: Mapped[str | None] = mapped_column(ForeignKey("import_rows.id"), nullable=True)
    raw_row_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    normalized_row_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    validation_errors_json: Mapped[list] = mapped_column(JSON, default=list)
    validation_warnings_json: Mapped[list] = mapped_column(JSON, default=list)
    dedupe_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    imported_record_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    imported_record_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class ImportedVersionMixin:
    record_version: Mapped[int] = mapped_column(Integer, nullable=False)
    version_status: Mapped[str] = mapped_column(String(16), nullable=False)
    normalized_content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    source_import_row_id: Mapped[str] = mapped_column(ForeignKey("import_rows.id"), nullable=False)
    data_classification: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    superseded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ImportedOrder(ImportedVersionMixin, Base):
    __tablename__ = "orders_imported"
    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_orders_imported_amount"),
        CheckConstraint("length(currency) = 3 AND currency = upper(currency)", name="ck_orders_imported_currency"),
        CheckConstraint("fulfillment_status IN ('unfulfilled', 'fulfilled', 'partially_fulfilled', 'cancelled')", name="ck_orders_imported_fulfillment"),
        CheckConstraint("version_status IN ('active', 'superseded')", name="ck_orders_imported_version_status"),
        CheckConstraint("record_version >= 1", name="ck_orders_imported_record_version"),
        CheckConstraint("data_classification = 'anonymised_or_synthetic_only'", name="ck_orders_imported_classification"),
        Index("uq_orders_imported_active_reference", "order_reference", unique=True, postgresql_where=text("version_status = 'active'"), sqlite_where=text("version_status = 'active'")),
        Index("ix_orders_imported_reference_version", "order_reference", "record_version"),
        Index("ix_orders_imported_content_hash", "order_reference", "normalized_content_hash"),
    )
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    order_reference: Mapped[str] = mapped_column(String(255), nullable=False)
    customer_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    order_created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    fulfillment_status: Mapped[str] = mapped_column(String(32), nullable=False)
    shipping_address_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    tracking_number: Mapped[str | None] = mapped_column(String(255), nullable=True)
    carrier: Mapped[str | None] = mapped_column(String(255), nullable=True)
    merchant_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)


class ImportedShipmentEvent(ImportedVersionMixin, Base):
    __tablename__ = "shipment_events_imported"
    __table_args__ = (
        CheckConstraint("order_reference IS NOT NULL OR tracking_number IS NOT NULL", name="ck_shipment_identity"),
        CheckConstraint("event_type IN ('label_created', 'picked_up', 'in_transit', 'out_for_delivery', 'delivered', 'exception', 'returned')", name="ck_shipment_event_type"),
        CheckConstraint("version_status IN ('active', 'superseded')", name="ck_shipment_version_status"),
        CheckConstraint("record_version >= 1", name="ck_shipment_record_version"),
        CheckConstraint("data_classification = 'anonymised_or_synthetic_only'", name="ck_shipment_classification"),
        CheckConstraint("(gps_latitude IS NULL AND gps_longitude IS NULL) OR (gps_latitude IS NOT NULL AND gps_longitude IS NOT NULL)", name="ck_shipment_gps_pair"),
        CheckConstraint("gps_latitude IS NULL OR gps_latitude BETWEEN -90 AND 90", name="ck_shipment_latitude_range"),
        CheckConstraint("gps_longitude IS NULL OR gps_longitude BETWEEN -180 AND 180", name="ck_shipment_longitude_range"),
        Index("uq_shipment_events_imported_active_reference", "event_reference", unique=True, postgresql_where=text("version_status = 'active'"), sqlite_where=text("version_status = 'active'")),
        Index("ix_shipment_events_imported_reference_version", "event_reference", "record_version"),
        Index("ix_shipment_events_imported_order_reference", "order_reference"),
        Index("ix_shipment_events_imported_tracking_number", "tracking_number"),
        Index("ix_shipment_events_imported_content_hash", "event_reference", "normalized_content_hash"),
    )
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    event_reference: Mapped[str] = mapped_column(String(255), nullable=False)
    order_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    tracking_number: Mapped[str | None] = mapped_column(String(255), nullable=True)
    carrier: Mapped[str] = mapped_column(String(255), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    event_location: Mapped[str | None] = mapped_column(String(512), nullable=True)
    gps_latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    gps_longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6), nullable=True)
    delivery_proof_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    event_notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class ImportedCustomerMessage(ImportedVersionMixin, Base):
    __tablename__ = "customer_messages_imported"
    __table_args__ = (
        CheckConstraint("order_reference IS NOT NULL OR customer_reference IS NOT NULL", name="ck_message_identity"),
        CheckConstraint("direction IN ('inbound', 'outbound')", name="ck_message_direction"),
        CheckConstraint("channel IN ('email', 'chat', 'marketplace_message', 'other')", name="ck_message_channel"),
        CheckConstraint("length(message_text) <= 5000", name="ck_message_length"),
        CheckConstraint("version_status IN ('active', 'superseded')", name="ck_message_version_status"),
        CheckConstraint("record_version >= 1", name="ck_message_record_version"),
        CheckConstraint("data_classification = 'anonymised_or_synthetic_only'", name="ck_message_classification"),
        Index("uq_customer_messages_imported_active_reference", "message_reference", unique=True, postgresql_where=text("version_status = 'active'"), sqlite_where=text("version_status = 'active'")),
        Index("ix_customer_messages_imported_reference_version", "message_reference", "record_version"),
        Index("ix_customer_messages_imported_order_reference", "order_reference"),
        Index("ix_customer_messages_imported_customer_reference", "customer_reference"),
        Index("ix_customer_messages_imported_content_hash", "message_reference", "normalized_content_hash"),
    )
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    message_reference: Mapped[str] = mapped_column(String(255), nullable=False)
    order_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    customer_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    direction: Mapped[str] = mapped_column(String(16), nullable=False)
    channel: Mapped[str] = mapped_column(String(32), nullable=False)
    message_text: Mapped[str] = mapped_column(Text, nullable=False)
    message_category: Mapped[str | None] = mapped_column(String(64), nullable=True)


class ImportedRefundRequest(ImportedVersionMixin, Base):
    __tablename__ = "refund_requests_imported"
    __table_args__ = (
        CheckConstraint("requested_amount > 0", name="ck_refund_amount"),
        CheckConstraint("length(currency) = 3 AND currency = upper(currency)", name="ck_refund_currency"),
        CheckConstraint("reason_code = 'item_not_received'", name="ck_refund_reason"),
        CheckConstraint("request_status IN ('open', 'under_review', 'resolved', 'withdrawn')", name="ck_refund_status"),
        CheckConstraint("version_status IN ('active', 'superseded')", name="ck_refund_version_status"),
        CheckConstraint("record_version >= 1", name="ck_refund_record_version"),
        CheckConstraint("data_classification = 'anonymised_or_synthetic_only'", name="ck_refund_classification"),
        Index("uq_refund_requests_imported_active_reference", "refund_request_reference", unique=True, postgresql_where=text("version_status = 'active'"), sqlite_where=text("version_status = 'active'")),
        Index("ix_refund_requests_imported_reference_version", "refund_request_reference", "record_version"),
        Index("ix_refund_requests_imported_order_reference", "order_reference"),
        Index("ix_refund_requests_imported_content_hash", "refund_request_reference", "normalized_content_hash"),
    )
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    refund_request_reference: Mapped[str] = mapped_column(String(255), nullable=False)
    order_reference: Mapped[str] = mapped_column(String(255), nullable=False)
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reason_code: Mapped[str] = mapped_column(String(64), nullable=False)
    requested_amount: Mapped[Decimal] = mapped_column(Numeric(18, 4), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    request_status: Mapped[str] = mapped_column(String(32), nullable=False)
    customer_statement: Mapped[str | None] = mapped_column(Text, nullable=True)


class ImportAuditLog(Base):
    __tablename__ = "import_audit_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    import_batch_id: Mapped[str] = mapped_column(ForeignKey("import_batches.id"), index=True, nullable=False)
    actor_type: Mapped[str] = mapped_column(String(40), nullable=False)
    actor_id: Mapped[str] = mapped_column(String(120), nullable=False)
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    payload_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class ImportLink(Base):
    __tablename__ = "import_links"
    __table_args__ = (
        CheckConstraint("source_record_type IN ('orders_imported', 'shipment_events_imported', 'customer_messages_imported', 'refund_requests_imported')", name="ck_import_links_source_type"),
        CheckConstraint("target_record_type IS NULL OR target_record_type = 'orders_imported'", name="ck_import_links_target_type"),
        CheckConstraint("relationship_type IN ('shipment_for_order', 'message_for_order', 'refund_for_order')", name="ck_import_links_relationship_type"),
        CheckConstraint("linkage_method IN ('order_reference_exact', 'tracking_number_exact', 'customer_reference_unique', 'none')", name="ck_import_links_method"),
        CheckConstraint("linkage_status IN ('linked', 'ambiguous', 'unmatched', 'conflicting')", name="ck_import_links_status"),
        Index("ix_import_links_batch", "import_batch_id"),
        Index("ix_import_links_source", "source_record_type", "source_record_id", "source_record_version"),
    )
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    source_record_type: Mapped[str] = mapped_column(String(64), nullable=False)
    source_record_id: Mapped[str] = mapped_column(String(64), nullable=False)
    source_record_version: Mapped[int] = mapped_column(Integer, nullable=False)
    target_record_type: Mapped[str | None] = mapped_column(String(64), nullable=True)
    target_record_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    target_record_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    relationship_type: Mapped[str] = mapped_column(String(64), nullable=False)
    linkage_method: Mapped[str] = mapped_column(String(64), nullable=False)
    linkage_status: Mapped[str] = mapped_column(String(32), nullable=False)
    import_batch_id: Mapped[str] = mapped_column(ForeignKey("import_batches.id"), nullable=False)
    audit_metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class CaseCandidate(Base):
    __tablename__ = "case_candidates"
    __table_args__ = (
        CheckConstraint("status IN ('active', 'blocked', 'superseded')", name="ck_case_candidates_status"),
        CheckConstraint("data_classification = 'anonymised_or_synthetic_only'", name="ck_case_candidates_classification"),
        Index("uq_case_candidates_active_refund_reference", "refund_request_reference", unique=True, postgresql_where=text("status = 'active'"), sqlite_where=text("status = 'active'")),
        Index("ix_case_candidates_refund_version", "refund_request_id", "refund_request_version"),
    )
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    refund_request_reference: Mapped[str] = mapped_column(String(255), nullable=False)
    refund_request_id: Mapped[str] = mapped_column(String(64), nullable=False)
    refund_request_version: Mapped[int] = mapped_column(Integer, nullable=False)
    order_id: Mapped[str] = mapped_column(String(64), nullable=False)
    order_version: Mapped[int] = mapped_column(Integer, nullable=False)
    current_evidence_json: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    blocking_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    import_batch_id: Mapped[str] = mapped_column(ForeignKey("import_batches.id"), nullable=False)
    data_classification: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    triage_category: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    triage_reason_codes_json: Mapped[list] = mapped_column(JSON, default=list)
    suggested_next_action: Mapped[str | None] = mapped_column(Text, nullable=True)
    priority_reasons_json: Mapped[list] = mapped_column(JSON, default=list)
    evaluated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rule_engine_version: Mapped[str | None] = mapped_column(String(64), nullable=True)


class CandidateScore(Base):
    __tablename__ = "candidate_scores"
    __table_args__ = (
        CheckConstraint("score >= 0 AND score <= 100", name="ck_candidate_scores_range"),
        CheckConstraint("score_version >= 1", name="ck_candidate_scores_version"),
        Index("uq_candidate_scores_version", "candidate_id", "score_version", unique=True),
    )
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    candidate_id: Mapped[str] = mapped_column(ForeignKey("case_candidates.id"), nullable=False, index=True)
    score: Mapped[int] = mapped_column(Integer, nullable=False)
    score_version: Mapped[int] = mapped_column(Integer, nullable=False)
    input_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    breakdown_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    missing_components_json: Mapped[list] = mapped_column(JSON, default=list)
    linked_records_json: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

