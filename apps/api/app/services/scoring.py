import hashlib, json, uuid
from sqlalchemy.orm import Session
from ..models import CandidateScore, CaseCandidate, ImportLink, ImportedCustomerMessage, ImportedOrder, ImportedRefundRequest, ImportedShipmentEvent

SCORE_VERSION="1.0"

def _hash(value): return hashlib.sha256(json.dumps(value,sort_keys=True,default=str,separators=(",",":")).encode()).hexdigest()

def linked_evidence_records(db: Session, candidate: CaseCandidate):
    """Return only evidence explicitly linked to this candidate's order.

    Do not re-query by free-form fields here: a record with a matching text
    field may have been marked ambiguous or conflicting by the linker.
    """
    links=(candidate.current_evidence_json or {}).get("links", [])
    shipments=[]; messages=[]; seen=set()
    for item in links:
        key=(item.get("record_type"),item.get("record_id"),item.get("record_version"))
        if key in seen: continue
        seen.add(key)
        if item.get("record_type") == "shipment_events_imported":
            record=db.get(ImportedShipmentEvent,item.get("record_id"))
            if record and record.version_status == "active" and record.record_version == item.get("record_version"): shipments.append(record)
        elif item.get("record_type") == "customer_messages_imported":
            record=db.get(ImportedCustomerMessage,item.get("record_id"))
            if record and record.version_status == "active" and record.record_version == item.get("record_version"): messages.append(record)
    return shipments, messages

def calculate_score(db: Session, candidate: CaseCandidate) -> CandidateScore:
    order=db.get(ImportedOrder,candidate.order_id); refund=db.get(ImportedRefundRequest,candidate.refund_request_id)
    shipments, messages=linked_evidence_records(db,candidate)
    conflicts=db.query(ImportLink).filter(ImportLink.target_record_id==order.id,ImportLink.linkage_status=="conflicting").count()
    terminal=[x for x in shipments if x.event_type in ("out_for_delivery","delivered","exception")]
    proof=[x for x in shipments if x.delivery_proof_reference]
    missing=[]; breakdown={}; records=[{"type":"orders_imported","id":order.id,"version":order.record_version},{"type":"refund_requests_imported","id":refund.id,"version":refund.record_version}]
    def part(name,points,ok,missing_name):
        breakdown[name]={"points":points if ok else 0,"max_points":points,"satisfied":ok}
        if not ok: missing.append(missing_name)
    part("order_record",20,True,"order_record")
    part("shipment_events",20,bool(shipments),"shipment_events")
    part("last_mile_delivery",20,bool(terminal),"last_mile_delivery")
    part("delivery_proof",15,bool(proof),"delivery_proof")
    part("customer_statement_or_refund",10,bool(refund.customer_statement or refund),"customer_statement_or_refund")
    timeline_ok=bool(shipments) and all(x.occurred_at for x in shipments)
    part("timeline",10,timeline_ok,"timeline")
    part("data_consistency",5,conflicts==0,"data_consistency")
    records += [{"type":"shipment_events_imported","id":x.id,"version":x.record_version} for x in shipments] + [{"type":"customer_messages_imported","id":x.id,"version":x.record_version} for x in messages]
    score=sum(x["points"] for x in breakdown.values())
    inputs={"score_version":SCORE_VERSION,"records":records,"conflicts":conflicts,"breakdown":breakdown}
    input_hash=_hash(inputs)
    latest=db.query(CandidateScore).filter_by(candidate_id=candidate.id).order_by(CandidateScore.score_version.desc()).first()
    if latest and latest.input_hash==input_hash: return latest
    next_version=(latest.score_version if latest else 0)+1
    row=CandidateScore(id=f"score_{uuid.uuid4().hex}",candidate_id=candidate.id,score=score,score_version=next_version,input_hash=input_hash,breakdown_json=breakdown,missing_components_json=missing,linked_records_json=records)
    db.add(row); db.flush(); return row

def priority_for(db: Session, candidate: CaseCandidate, score: CandidateScore):
    order=db.get(ImportedOrder,candidate.order_id); refund=db.get(ImportedRefundRequest,candidate.refund_request_id)
    if float(order.amount)>=500 and refund.request_status=="open": return "high"
    if score.score<70 or score.missing_components_json: return "medium"
    return "low"
