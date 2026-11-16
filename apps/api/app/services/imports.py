import csv
import hashlib
import io
import json
import uuid
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from ..models import ImportAuditLog, ImportBatch, ImportRow, ImportedCustomerMessage, ImportedOrder, ImportedRefundRequest, ImportedShipmentEvent
from ..config import SANDBOX_REVIEWER
from ..schemas.imports import DATA_CLASSIFICATION
from ..time_utils import utc_now

SUCCESSFUL_STATUSES = ("imported", "imported_with_errors")
ALIASES = {
    "orders": {"order_id": "order_reference", "order_number": "order_reference", "customer_id": "customer_reference", "created_at": "order_created_at", "total": "amount", "status": "fulfillment_status", "tracking": "tracking_number"},
    "shipment_events": {"shipment_event_id": "event_reference", "order_id": "order_reference", "tracking": "tracking_number", "timestamp": "occurred_at", "status": "event_type", "latitude": "gps_latitude", "longitude": "gps_longitude"},
    "customer_messages": {"message_id": "message_reference", "order_id": "order_reference", "customer_id": "customer_reference", "created_at": "sent_at", "text": "message_text", "type": "message_category"},
    "refund_requests": {"refund_id": "refund_request_reference", "order_id": "order_reference", "created_at": "requested_at", "reason": "reason_code", "amount": "requested_amount", "status": "request_status"},
}
REQUIRED = {
    "orders": {"order_reference", "order_created_at", "amount", "currency", "fulfillment_status"},
    "shipment_events": {"event_reference", "carrier", "event_type", "occurred_at"},
    "customer_messages": {"message_reference", "sent_at", "direction", "channel", "message_text"},
    "refund_requests": {"refund_request_reference", "order_reference", "requested_at", "reason_code", "requested_amount", "currency", "request_status"},
}
CANONICAL = {
    "orders": {"order_reference", "customer_reference", "order_created_at", "amount", "currency", "fulfillment_status", "shipping_address", "tracking_number", "carrier", "merchant_reference"},
    "shipment_events": {"event_reference", "order_reference", "tracking_number", "carrier", "event_type", "occurred_at", "event_location", "gps_latitude", "gps_longitude", "delivery_proof_reference", "event_notes"},
    "customer_messages": {"message_reference", "order_reference", "customer_reference", "sent_at", "direction", "channel", "message_text", "message_category"},
    "refund_requests": {"refund_request_reference", "order_reference", "requested_at", "reason_code", "requested_amount", "currency", "request_status", "customer_statement"},
}


def _hash(value: Any) -> str:
    raw = value if isinstance(value, bytes) else json.dumps(value, sort_keys=True, separators=(",", ":"), default=str).encode()
    return hashlib.sha256(raw).hexdigest()


def _json_safe(value: Any) -> Any:
    """Preserve canonical values while making JSON audit/row storage safe."""
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, dict):
        return {key: _json_safe(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_safe(item) for item in value]
    return value


def _error(field: str, code: str, message: str) -> dict:
    return {"field": field, "code": code, "message": message}


def _parse_time(value: str, field: str, errors: list[dict]):
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            raise ValueError
        return parsed.astimezone(timezone.utc)
    except (TypeError, ValueError):
        errors.append(_error(field, "invalid_datetime", "must be an ISO 8601 timestamp with timezone"))
        return None


def _decimal(value: str, field: str, errors: list[dict]):
    try:
        amount = Decimal(str(value))
        if not amount.is_finite() or amount <= 0:
            raise InvalidOperation
        return amount.quantize(Decimal("0.0001"))
    except (InvalidOperation, ValueError):
        errors.append(_error(field, "invalid_positive_decimal", "must be a positive decimal"))
        return None


def _normalise(data_type: str, row: dict[str, str], mapping: dict[str, str] | None = None) -> tuple[dict, list[dict], list[dict], str | None]:
    aliases = ALIASES[data_type]
    chosen = mapping or {header: aliases.get(header.strip(), header.strip()) for header in row}
    normalized: dict = {}
    errors: list[dict] = []
    warnings: list[dict] = []
    for header, value in row.items():
        field = chosen.get(header)
        if field in CANONICAL[data_type]:
            if field in normalized:
                errors.append(_error(field, "duplicate_mapping", "a canonical field can only be mapped once"))
            else:
                normalized[field] = value.strip() if isinstance(value, str) else value
        elif header:
            warnings.append(_error(header, "unrecognized_column", "column is not recognised and was excluded"))
    for field in REQUIRED[data_type]:
        if not normalized.get(field): errors.append(_error(field, "required", "field is required"))
    if data_type == "orders":
        normalized["order_created_at"] = _parse_time(normalized.get("order_created_at", ""), "order_created_at", errors)
        normalized["amount"] = _decimal(normalized.get("amount", ""), "amount", errors)
        if normalized.get("currency", "") != normalized.get("currency", "").upper() or len(normalized.get("currency", "")) != 3: errors.append(_error("currency", "invalid_iso_currency", "must be a three-letter uppercase ISO 4217 code"))
        if normalized.get("fulfillment_status") not in {"unfulfilled", "fulfilled", "partially_fulfilled", "cancelled"}: errors.append(_error("fulfillment_status", "invalid_value", "unsupported fulfillment status"))
        key = normalized.get("order_reference")
    elif data_type == "shipment_events":
        if not normalized.get("order_reference") and not normalized.get("tracking_number"): errors.append(_error("order_reference", "identity_required", "order_reference or tracking_number is required"))
        normalized["occurred_at"] = _parse_time(normalized.get("occurred_at", ""), "occurred_at", errors)
        if normalized.get("event_type") not in {"label_created", "picked_up", "in_transit", "out_for_delivery", "delivered", "exception", "returned"}: errors.append(_error("event_type", "invalid_value", "unsupported shipment event type"))
        for field, minimum, maximum in (("gps_latitude", Decimal("-90"), Decimal("90")), ("gps_longitude", Decimal("-180"), Decimal("180"))):
            if normalized.get(field):
                try:
                    normalized[field] = Decimal(normalized[field])
                    if not minimum <= normalized[field] <= maximum: raise InvalidOperation
                except (InvalidOperation, ValueError): errors.append(_error(field, "invalid_gps", "coordinate is outside permitted range"))
            else:
                # CSV empty cells are semantically absent coordinates, not an
                # invalid empty string for Numeric columns.
                normalized[field] = None
        if bool(normalized.get("gps_latitude")) != bool(normalized.get("gps_longitude")): errors.append(_error("gps", "pair_required", "latitude and longitude must be supplied together"))
        key = normalized.get("event_reference")
    elif data_type == "customer_messages":
        if not normalized.get("order_reference") and not normalized.get("customer_reference"): errors.append(_error("order_reference", "identity_required", "order_reference or customer_reference is required"))
        normalized["sent_at"] = _parse_time(normalized.get("sent_at", ""), "sent_at", errors)
        if normalized.get("direction") not in {"inbound", "outbound"}: errors.append(_error("direction", "invalid_value", "unsupported direction"))
        if normalized.get("channel") not in {"email", "chat", "marketplace_message", "other"}: errors.append(_error("channel", "invalid_value", "unsupported channel"))
        if len(normalized.get("message_text", "")) > 5000: errors.append(_error("message_text", "too_long", "message text must be 5000 characters or fewer"))
        key = normalized.get("message_reference")
    else:
        normalized["requested_at"] = _parse_time(normalized.get("requested_at", ""), "requested_at", errors)
        normalized["requested_amount"] = _decimal(normalized.get("requested_amount", ""), "requested_amount", errors)
        if normalized.get("reason_code") != "item_not_received": errors.append(_error("reason_code", "invalid_value", "only item_not_received is supported"))
        if normalized.get("currency", "") != normalized.get("currency", "").upper() or len(normalized.get("currency", "")) != 3: errors.append(_error("currency", "invalid_iso_currency", "must be a three-letter uppercase ISO 4217 code"))
        if normalized.get("request_status") not in {"open", "under_review", "resolved", "withdrawn"}: errors.append(_error("request_status", "invalid_value", "unsupported request status"))
        key = normalized.get("refund_request_reference")
    return normalized, errors, warnings, key


def _model_for(data_type: str):
    return {"orders": (ImportedOrder, "order_reference"), "shipment_events": (ImportedShipmentEvent, "event_reference"), "customer_messages": (ImportedCustomerMessage, "message_reference"), "refund_requests": (ImportedRefundRequest, "refund_request_reference")}[data_type]


def _new_record(data_type: str, row: dict, row_id: str, version: int, content_hash: str):
    base = dict(id=f"imp_{uuid.uuid4().hex}", record_version=version, version_status="active", normalized_content_hash=content_hash, source_import_row_id=row_id, data_classification=DATA_CLASSIFICATION)
    if data_type == "orders": return ImportedOrder(**base, order_reference=row["order_reference"], customer_reference=row.get("customer_reference") or None, order_created_at=row["order_created_at"], amount=row["amount"], currency=row["currency"], fulfillment_status=row["fulfillment_status"], tracking_number=row.get("tracking_number") or None, carrier=row.get("carrier") or None, merchant_reference=row.get("merchant_reference") or None)
    if data_type == "shipment_events": return ImportedShipmentEvent(**base, event_reference=row["event_reference"], order_reference=row.get("order_reference") or None, tracking_number=row.get("tracking_number") or None, carrier=row["carrier"], event_type=row["event_type"], occurred_at=row["occurred_at"], event_location=row.get("event_location") or None, gps_latitude=row.get("gps_latitude"), gps_longitude=row.get("gps_longitude"), delivery_proof_reference=row.get("delivery_proof_reference") or None, event_notes=row.get("event_notes") or None)
    if data_type == "customer_messages": return ImportedCustomerMessage(**base, message_reference=row["message_reference"], order_reference=row.get("order_reference") or None, customer_reference=row.get("customer_reference") or None, sent_at=row["sent_at"], direction=row["direction"], channel=row["channel"], message_text=row["message_text"], message_category=row.get("message_category") or None)
    return ImportedRefundRequest(**base, refund_request_reference=row["refund_request_reference"], order_reference=row["order_reference"], requested_at=row["requested_at"], reason_code=row["reason_code"], requested_amount=row["requested_amount"], currency=row["currency"], request_status=row["request_status"], customer_statement=row.get("customer_statement") or None)


def preview_csv(db: Session, *, data_type: str, filename: str, raw_bytes: bytes, mapping: dict[str, str] | None = None, idempotency_key: str | None = None):
    """Persist only the auditable preview; no imported business record is created."""
    try:
        text_content = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("CSV must be UTF-8 encoded") from exc
    if len(raw_bytes) > 1_000_000: raise ValueError("CSV exceeds the 1 MB limit")
    digest = _hash(raw_bytes)
    reader = csv.DictReader(io.StringIO(text_content))
    if not reader.fieldnames: raise ValueError("CSV header row is required")
    provided_mapping = mapping or {}
    resolved_mapping = {header: provided_mapping.get(header, ALIASES[data_type].get(header.strip(), header.strip())) for header in reader.fieldnames}
    canonical_targets = [value for value in resolved_mapping.values() if value in CANONICAL[data_type]]
    if len(canonical_targets) != len(set(canonical_targets)): raise ValueError("Each canonical field may be mapped only once")
    missing = REQUIRED[data_type] - set(canonical_targets)
    if missing: raise ValueError(f"Required fields are not mapped: {', '.join(sorted(missing))}")
    batch = ImportBatch(id=f"batch_{uuid.uuid4().hex}", data_type=data_type, original_filename=filename, sha256=digest, idempotency_key=idempotency_key, status="validating", schema_version="1.0", column_mapping_json=resolved_mapping, data_classification=DATA_CLASSIFICATION, created_by=SANDBOX_REVIEWER)
    db.add(batch)
    try:
        seen: dict[str, str] = {}
        for num, raw in enumerate(reader, start=2):
            source_hash = _hash(raw)
            normalized, errors, warnings, key = _normalise(data_type, raw, resolved_mapping)
            duplicate_of = seen.get(source_hash)
            normalized_json = _json_safe(normalized)
            row = ImportRow(id=f"row_{uuid.uuid4().hex}", import_batch_id=batch.id, source_row_number=num, row_status="duplicate" if duplicate_of else ("rejected" if errors else ("warning" if warnings else "valid")), source_hash=source_hash, normalized_content_hash=None if errors else _hash(normalized_json), duplicate_of_row_id=duplicate_of, raw_row_json={key: raw.get(header, "") for header, key in resolved_mapping.items() if key in CANONICAL[data_type]}, normalized_row_json=normalized_json if not errors else None, validation_errors_json=errors, validation_warnings_json=warnings, dedupe_key=key)
            db.add(row); db.flush(); seen.setdefault(source_hash, row.id)
            if duplicate_of: batch.duplicate_rows += 1
            elif errors: batch.rejected_rows += 1
            elif warnings: batch.warning_rows += 1
            else: batch.valid_rows += 1
            batch.total_rows += 1
        batch.status = "preview_ready"; batch.completed_at = utc_now()
        db.add(ImportAuditLog(import_batch_id=batch.id, actor_type="system", actor_id=SANDBOX_REVIEWER, action="import_batch_preview_created", payload_json={"data_type": data_type, "sha256": digest, "total_rows": batch.total_rows}))
        db.commit(); return batch
    except Exception:
        db.rollback(); raise


def commit_preview(db: Session, batch_id: str, _attempt: int = 0):
    batch = db.query(ImportBatch).filter_by(id=batch_id).with_for_update().first()
    if not batch: raise ValueError("Import batch not found")
    if batch.status in SUCCESSFUL_STATUSES:
        return batch, True
    if batch.status != "preview_ready": raise ValueError("Only preview_ready batches can be committed")
    existing = db.query(ImportBatch).filter(ImportBatch.id != batch.id, ImportBatch.data_type == batch.data_type, ImportBatch.status.in_(SUCCESSFUL_STATUSES), ((ImportBatch.sha256 == batch.sha256) | ((ImportBatch.idempotency_key == batch.idempotency_key) if batch.idempotency_key else False))).first()
    if existing:
        batch.status = "failed"; batch.completed_at = utc_now()
        db.add(ImportAuditLog(import_batch_id=batch.id, actor_type="system", actor_id=SANDBOX_REVIEWER, action="import_batch_reused_idempotently", payload_json={"existing_batch_id": existing.id}))
        db.commit(); return existing, True
    try:
        model, ref_field = _model_for(batch.data_type)
        rows = db.query(ImportRow).filter(ImportRow.import_batch_id == batch.id, ImportRow.row_status.in_(("valid", "warning"))).order_by(ImportRow.source_row_number).all()
        for row in rows:
            normalized, errors, _, key = _normalise(batch.data_type, row.raw_row_json)
            if errors: raise ValueError("Preview row validation changed unexpectedly")
            active = db.query(model).filter(getattr(model, ref_field) == key, model.version_status == "active").with_for_update().first()
            if active and active.normalized_content_hash == row.normalized_content_hash:
                row.row_status = "duplicate"; row.duplicate_of_row_id = active.source_import_row_id; batch.duplicate_rows += 1; continue
            version = 1
            if active:
                version = active.record_version + 1; active.version_status = "superseded"; active.superseded_at = utc_now()
            record = _new_record(batch.data_type, normalized, row.id, version, row.normalized_content_hash)
            db.add(record); db.flush()
            row.row_status = "imported"; row.imported_record_type = record.__tablename__; row.imported_record_id = record.id
        batch.status = "imported_with_errors" if batch.rejected_rows else "imported"; batch.completed_at = utc_now()
        from .linking import link_batch
        link_batch(db, batch)
        db.add(ImportAuditLog(import_batch_id=batch.id, actor_type="system", actor_id=SANDBOX_REVIEWER, action="import_batch_committed", payload_json={"data_type": batch.data_type, "sha256": batch.sha256}))
        db.commit(); return batch, False
    except IntegrityError:
        db.rollback()
        if _attempt == 0: return commit_preview(db, batch_id, _attempt=1)
        raise
    except Exception:
        db.rollback(); raise
