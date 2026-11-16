"""Deterministic, explainable links for imported synthetic/anonymised records."""
import uuid
from sqlalchemy.orm import Session
from ..config import SANDBOX_REVIEWER
from ..models import CaseCandidate, ImportAuditLog, ImportBatch, ImportLink, ImportedCustomerMessage, ImportedOrder, ImportedRefundRequest, ImportedShipmentEvent
from ..schemas.imports import DATA_CLASSIFICATION
from ..time_utils import utc_now

def _active(db, model): return db.query(model).filter(model.version_status == "active")
def _link(db, batch_id, source, source_type, relationship, method, status, targets, reason):
    # One result per target for linked results; a single no-target record for
    # ambiguous/unmatched/conflicting outcomes preserves the blocking reason.
    target_list = targets if status == "linked" else [None]
    links=[]
    for target in target_list:
        metadata={"reason": reason, "candidate_count": len(targets), "candidate_order_references":[item.order_reference for item in targets]}
        link = ImportLink(id=f"link_{uuid.uuid4().hex}", source_record_type=source_type, source_record_id=source.id, source_record_version=source.record_version, target_record_type="orders_imported" if target else None, target_record_id=target.id if target else None, target_record_version=target.record_version if target else None, relationship_type=relationship, linkage_method=method, linkage_status=status, import_batch_id=batch_id, audit_metadata_json=metadata)
        db.add(link); links.append(link)
    return links

def _shipment_link(db, batch_id, source):
    by_order = _active(db, ImportedOrder).filter(ImportedOrder.order_reference == source.order_reference).all() if source.order_reference else []
    by_tracking = _active(db, ImportedOrder).filter(ImportedOrder.tracking_number == source.tracking_number).all() if source.tracking_number else []
    if by_order and by_tracking and {x.id for x in by_order} != {x.id for x in by_tracking}:
        conflict_targets={item.id:item for item in [*by_order,*by_tracking]}.values()
        return _link(db,batch_id,source,"shipment_events_imported","shipment_for_order","order_reference_exact","conflicting",list(conflict_targets),"order_reference and tracking_number resolve to different orders")
    candidates = by_order or by_tracking; method = "order_reference_exact" if by_order else "tracking_number_exact"
    if len(candidates)==1: return _link(db,batch_id,source,"shipment_events_imported","shipment_for_order",method,"linked",candidates,"unique exact match")
    return _link(db,batch_id,source,"shipment_events_imported","shipment_for_order",method if candidates else "none","ambiguous" if candidates else "unmatched",candidates,"multiple exact candidates" if candidates else "no exact candidate")

def _message_link(db, batch_id, source):
    by_order = _active(db, ImportedOrder).filter(ImportedOrder.order_reference == source.order_reference).all() if source.order_reference else []
    if by_order:
        return _link(db,batch_id,source,"customer_messages_imported","message_for_order","order_reference_exact","linked" if len(by_order)==1 else "ambiguous",by_order,"order reference match" if len(by_order)==1 else "multiple order references")
    by_customer = _active(db, ImportedOrder).filter(ImportedOrder.customer_reference == source.customer_reference).all() if source.customer_reference else []
    return _link(db,batch_id,source,"customer_messages_imported","message_for_order","customer_reference_unique" if by_customer else "none","linked" if len(by_customer)==1 else ("ambiguous" if by_customer else "unmatched"),by_customer,"unique customer reference" if len(by_customer)==1 else ("multiple customer candidates" if by_customer else "no candidate"))

def _refund_link_and_candidate(db, batch_id, source):
    orders = _active(db, ImportedOrder).filter(ImportedOrder.order_reference == source.order_reference).all()
    if len(orders) != 1:
        status = "ambiguous" if orders else "unmatched"; _link(db,batch_id,source,"refund_requests_imported","refund_for_order","order_reference_exact" if orders else "none",status,orders,"multiple order candidates" if orders else "no order candidate"); return
    order=orders[0]
    if order.amount != source.requested_amount or order.currency != source.currency:
        _link(db,batch_id,source,"refund_requests_imported","refund_for_order","order_reference_exact","conflicting",[order],"order amount or currency conflicts with refund request"); return
    _link(db,batch_id,source,"refund_requests_imported","refund_for_order","order_reference_exact","linked",[order],"unique order and matching amount/currency")
    if source.request_status != "open" or source.reason_code != "item_not_received": return
    existing = db.query(CaseCandidate).filter(CaseCandidate.refund_request_reference == source.refund_request_reference, CaseCandidate.status == "active").with_for_update().first()
    # A refund is the candidate trigger, not evidence for a different refund.
    # Keep the current evidence set limited to shipment/message material linked
    # to this order; the candidate already stores its own refund reference.
    evidence_links = db.query(ImportLink).filter(ImportLink.target_record_id == order.id, ImportLink.linkage_status == "linked", ImportLink.relationship_type.in_(("shipment_for_order", "message_for_order"))).order_by(ImportLink.created_at, ImportLink.id).all()
    # ImportLink is append-only, so re-evaluation creates historical link
    # observations. A candidate must keep only the most recent observation for
    # each immutable imported record version, otherwise Case creation would
    # duplicate the same source evidence.
    latest_links = {(x.source_record_type, x.source_record_id, x.source_record_version): x for x in evidence_links}
    evidence = [{"record_type": x.source_record_type, "record_id": x.source_record_id, "record_version": x.source_record_version, "link_id": x.id} for x in latest_links.values()]
    if existing and existing.refund_request_id == source.id and existing.refund_request_version == source.record_version:
        existing.current_evidence_json={"links":evidence}; existing.updated_at=utc_now(); return
    if existing: existing.status="superseded"; existing.updated_at=utc_now()
    db.add(CaseCandidate(id=f"candidate_{uuid.uuid4().hex}", refund_request_reference=source.refund_request_reference, refund_request_id=source.id, refund_request_version=source.record_version, order_id=order.id, order_version=order.record_version, current_evidence_json={"links":evidence}, status="active", import_batch_id=batch_id, data_classification=DATA_CLASSIFICATION))

def link_batch(db: Session, batch: ImportBatch):
    """Called inside the import Commit transaction after records exist."""
    # Re-evaluate active records on every successful commit. Links are append-only
    # observations, so an earlier unmatched result remains traceable when a later
    # import supplies the order needed for an exact match.
    for source in _active(db, ImportedShipmentEvent).all(): _shipment_link(db,batch.id,source)
    # SessionLocal deliberately disables autoflush.  Persist the relationship
    # observations before collecting them into a candidate evidence snapshot.
    db.flush()
    for source in _active(db, ImportedCustomerMessage).all(): _message_link(db,batch.id,source)
    db.flush()
    for source in _active(db, ImportedRefundRequest).all(): _refund_link_and_candidate(db,batch.id,source)
    db.add(ImportAuditLog(import_batch_id=batch.id, actor_type="system", actor_id=SANDBOX_REVIEWER, action="deterministic_links_created", payload_json={"batch_id":batch.id}))
