import uuid
from decimal import Decimal
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from ..config import SANDBOX_REVIEWER
from ..database import get_db
from ..models import AuditLog, CandidateScore, Case, CaseCandidate, Evidence, EvidenceEvent, ImportBatch, ImportLink, ImportRow, ImportedCustomerMessage, ImportedOrder, ImportedRefundRequest, ImportedShipmentEvent, Order
from ..services.scoring import calculate_score, linked_evidence_records, priority_for
from ..services.triage import persist_candidate_triage

links_router=APIRouter(prefix="/api/import-links", tags=["import-links"])
candidates_router=APIRouter(prefix="/api/candidates", tags=["candidates"])
queue_router=APIRouter(prefix="/api/review-queue", tags=["review-queue"])

def _recommended_action(status):
    return {"ambiguous":"Resolve the identifier ambiguity with an exact order reference or tracking number before review.","unmatched":"Import or correct the matching order / tracking reference before review.","conflicting":"Reconcile the conflicting identifiers, amount, currency, or tracking relationship before review."}.get(status)

def _source_batch(db, link):
    """The source batch is where the underlying source record was imported.

    ImportLink.import_batch_id records the later batch that observed/recomputed
    a relationship, which can differ from the source record's own batch.
    """
    models={"orders_imported":ImportedOrder,"shipment_events_imported":ImportedShipmentEvent,"customer_messages_imported":ImportedCustomerMessage,"refund_requests_imported":ImportedRefundRequest}
    record_model=models.get(link.source_record_type)
    record=db.get(record_model,link.source_record_id) if record_model else None
    row=db.get(ImportRow,record.source_import_row_id) if record else None
    return db.get(ImportBatch,row.import_batch_id) if row else None

def view_link(link, db=None):
    metadata=link.audit_metadata_json or {}; batch=_source_batch(db,link) if db else None
    return {"id":link.id,"source":{"type":link.source_record_type,"id":link.source_record_id,"version":link.source_record_version},"target":({"type":link.target_record_type,"id":link.target_record_id,"version":link.target_record_version} if link.target_record_id else None),"relationship_type":link.relationship_type,"linkage_method":link.linkage_method,"linkage_status":link.linkage_status,"import_batch_id":link.import_batch_id,"link_observation_batch_id":link.import_batch_id,"source_batch":{"id":batch.id,"data_type":batch.data_type,"filename":batch.original_filename} if batch else {"id":link.import_batch_id},"candidate_matches":{"count":metadata.get("candidate_count",0),"order_references":metadata.get("candidate_order_references",[])},"blocking_reason":metadata.get("reason"),"recommended_manual_action":_recommended_action(link.linkage_status),"audit_metadata":metadata,"created_at":link.created_at.isoformat()}

def view_candidate(candidate,db):
    score=calculate_score(db,candidate); order=db.get(ImportedOrder,candidate.order_id); refund=db.get(ImportedRefundRequest,candidate.refund_request_id)
    triage=persist_candidate_triage(candidate,score,priority_for(db,candidate,score))
    evidence_ids={item.get("link_id") for item in (candidate.current_evidence_json or {}).get("links", [])}; direct=db.query(ImportLink).filter(ImportLink.source_record_id==candidate.refund_request_id).all(); links=direct+([db.get(ImportLink,x) for x in evidence_ids] if evidence_ids else [])
    return {"id":candidate.id,"status":candidate.status,"linkage_status":"linked","priority":triage["priority"],"triage_category":triage["triage_category"],"triage_reason_codes":triage["triage_reason_codes"],"suggested_next_action":triage["suggested_next_action"],"priority_reasons":triage["priority_reasons"],"evaluated_at":triage["evaluated_at"].isoformat(),"rule_engine_version":triage["rule_engine_version"],"refund_request":{"id":refund.id,"version":refund.record_version,"reference":refund.refund_request_reference,"status":refund.request_status,"amount":str(refund.requested_amount),"currency":refund.currency},"order":{"id":order.id,"version":order.record_version,"reference":order.order_reference,"amount":str(order.amount),"currency":order.currency,"carrier":order.carrier},"score":{"score":score.score,"score_version":score.score_version,"breakdown":score.breakdown_json,"missing_components":score.missing_components_json,"linked_records":score.linked_records_json},"links":[view_link(x) for x in links if x],"blocking_reason":candidate.blocking_reason,"data_source":"anonymised_or_synthetic_import","import_batch_id":candidate.import_batch_id,"created_at":candidate.created_at.isoformat()}

def view_demo_case_queue(case):
    category = "quick_review" if case.id == "DEMO-RET-001" else "manual_review" if case.id == "SBX-NRD-002" else "needs_evidence" if case.id == "SBX-NRD-003" else "quick_review"
    reason = {"quick_review":"申请在政策期限内，材料完整，等待人工确认。","manual_review":"签收地点、地址或物流材料存在冲突，需要人工复核。","needs_evidence":"缺少关键审核材料，暂不能直接处理。"}[category]
    priority = "high" if category == "manual_review" else "medium" if category == "needs_evidence" else "low"
    return {"id":case.id,"case_id":case.id,"status":case.status,"linkage_status":"linked","priority":priority,"triage_category":category,"triage_reason_codes":[category],"suggested_next_action":"进入人工确认" if category=="quick_review" else "生成补件沟通草稿" if category=="needs_evidence" else "查看冲突材料","priority_reasons":["高优先级：存在物流或地址冲突。" if priority=="high" else "中优先级：需要补充关键材料。" if priority=="medium" else "低优先级：材料较完整，可快速人工确认。"],"refund_request":{"reference":case.id,"amount":str(case.order.amount),"currency":case.order.currency},"order":{"reference":case.order.sandbox_order_ref,"carrier":"—"},"created_at":case.created_at.isoformat(),"data_source":"deidentified_demo"}

@links_router.get("")
def links(batch_id: str | None=None, db: Session=Depends(get_db)):
    query=db.query(ImportLink)
    if batch_id: query=query.filter_by(import_batch_id=batch_id)
    return [view_link(x,db) for x in query.order_by(ImportLink.created_at,ImportLink.id).all()]

@candidates_router.get("")
def candidates(db: Session=Depends(get_db)):
    rows=[view_candidate(x,db) for x in db.query(CaseCandidate).filter_by(status="active").order_by(CaseCandidate.created_at).all()]; db.commit(); return rows

@candidates_router.get("/{candidate_id}")
def candidate(candidate_id: str, db: Session=Depends(get_db)):
    found=db.get(CaseCandidate,candidate_id)
    if not found: raise HTTPException(status_code=404,detail="Case Candidate not found")
    result=view_candidate(found,db); db.commit(); return result

@queue_router.get("")
def review_queue(page:int=Query(1,ge=1),page_size:int=Query(20,ge=1,le=100),priority:str|None=None,triage_category:str|None=None,score_min:int|None=Query(None,ge=0,le=100),score_max:int|None=Query(None,ge=0,le=100),carrier:str|None=None,currency:str|None=None,refund_status:str|None=None,data_source:str|None=None,created_from:datetime|None=None,created_to:datetime|None=None,db:Session=Depends(get_db)):
    if score_min is not None and score_max is not None and score_min > score_max:
        raise HTTPException(status_code=422, detail="score_min must be less than or equal to score_max")
    if created_from and created_to and created_from > created_to:
        raise HTTPException(status_code=422, detail="created_from must be before or equal to created_to")
    items=[]
    for row in db.query(CaseCandidate).filter_by(status="active").all():
        item=view_candidate(row,db); refund=item["refund_request"]; order=item["order"]
        if priority and item["priority"]!=priority: continue
        if triage_category and item["triage_category"]!=triage_category: continue
        if score_min is not None and item["score"]["score"]<score_min: continue
        if score_max is not None and item["score"]["score"]>score_max: continue
        if carrier and order["carrier"]!=carrier: continue
        if currency and refund["currency"]!=currency: continue
        if refund_status and refund["status"]!=refund_status: continue
        if data_source and item["data_source"]!=data_source: continue
        if created_from and created_from.tzinfo is None: raise HTTPException(status_code=422, detail="created_from must include a timezone")
        if created_to and created_to.tzinfo is None: raise HTTPException(status_code=422, detail="created_to must include a timezone")
        if created_from and row.created_at < created_from.astimezone(timezone.utc): continue
        if created_to and row.created_at > created_to.astimezone(timezone.utc): continue
        items.append(item)
    for case in db.query(Case).filter(Case.id.in_(["DEMO-RET-001","DEMO-EXC-001","SBX-NRD-002","SBX-NRD-003"])).all():
        item=view_demo_case_queue(case)
        if priority and item["priority"]!=priority: continue
        if triage_category and item["triage_category"]!=triage_category: continue
        items.append(item)
    rank={"high":0,"medium":1,"low":2}; items.sort(key=lambda x:(rank[x["priority"]],x.get("score",{}).get("score",0),x["created_at"]))
    total=len(items); start=(page-1)*page_size; db.commit(); return {"items":items[start:start+page_size],"page":page,"page_size":page_size,"total":total,"note":"Queue priority is a deterministic review ordering, not a refund, denial, payment, or penalty decision."}

@queue_router.get("/data-resolution")
def data_resolution_queue(db:Session=Depends(get_db)):
    # Last observation per source version determines whether it still needs data resolution.
    latest={}
    for link in db.query(ImportLink).order_by(ImportLink.created_at,ImportLink.id).all(): latest[(link.source_record_type,link.source_record_id,link.source_record_version)]=link
    return {"items":[view_link(x,db) for x in latest.values() if x.linkage_status in ("ambiguous","unmatched","conflicting")],"note":"These records are excluded from the normal review queue and cannot enter Agent analysis automatically."}

@candidates_router.post("/{candidate_id}/start-review")
def start_review(candidate_id:str,db:Session=Depends(get_db)):
    candidate=db.query(CaseCandidate).filter_by(id=candidate_id,status="active").with_for_update().first()
    if not candidate: raise HTTPException(status_code=404,detail="Active Case Candidate not found")
    existing=db.query(Case).filter_by(candidate_id=candidate.id).first()
    if existing: return {"case_id":existing.id,"reused":True}
    score=calculate_score(db,candidate); order_source=db.get(ImportedOrder,candidate.order_id); refund=db.get(ImportedRefundRequest,candidate.refund_request_id)
    case_id=f"IMP-{candidate.id[-20:]}"; snapshot={"candidate_id":candidate.id,"order":{"id":order_source.id,"version":order_source.record_version},"refund_request":{"id":refund.id,"version":refund.record_version},"score":{"score":score.score,"score_version":score.score_version,"breakdown":score.breakdown_json,"missing_components":score.missing_components_json,"linked_records":score.linked_records_json}}
    case=Case(id=case_id,title=f"Imported candidate: {refund.refund_request_reference}",status="evidence_ready",dispute_type="item_not_received",claimant_statement=refund.customer_statement or "Imported synthetic refund request",data_origin="imported_sandbox",candidate_id=candidate.id,imported_data_snapshot_json=snapshot)
    case.order=Order(sandbox_order_ref=order_source.order_reference,item_description="Imported synthetic order",amount=Decimal(order_source.amount),currency=order_source.currency,shipping_address="Imported anonymised/synthetic data",fulfillment_status=order_source.fulfillment_status); db.add(case); db.flush()
    sources=[("order_record",order_source.id,order_source.record_version,"Imported order",order_source.order_created_at,{"imported_record_type":"orders_imported","imported_record_id":order_source.id,"record_version":order_source.record_version}), ("refund_record",refund.id,refund.record_version,"Imported refund request",refund.requested_at,{"imported_record_type":"refund_requests_imported","imported_record_id":refund.id,"record_version":refund.record_version})]
    shipments, messages=linked_evidence_records(db,candidate)
    sources += [("delivery_proof" if x.delivery_proof_reference else "carrier_event",x.id,x.record_version,x.event_type,x.occurred_at,{"imported_record_type":"shipment_events_imported","imported_record_id":x.id,"record_version":x.record_version,"delivery_proof_reference":x.delivery_proof_reference}) for x in shipments]
    sources += [("customer_message",x.id,x.record_version,"Imported customer message",x.sent_at,{"imported_record_type":"customer_messages_imported","imported_record_id":x.id,"record_version":x.record_version}) for x in messages]
    for index,(kind,source_id,version,title,occurred,content) in enumerate(sources,1):
        evidence=Evidence(id=f"{case.id}-EV-{index:03}",case_id=case.id,type=kind,source="imported_anonymised_or_synthetic",title=title,summary=title,occurred_at=occurred,reliability="high",content_json=content); db.add(evidence); db.flush(); db.add(EvidenceEvent(evidence_id=evidence.id,event_type=kind,occurred_at=occurred,details_json=content))
    db.add(AuditLog(case_id=case.id,actor_type="human_reviewer",actor_id=SANDBOX_REVIEWER,action="candidate_review_started",payload_json={"candidate_id":candidate.id,"score_version":score.score_version,"imported_data_snapshot":snapshot})); db.commit(); return {"case_id":case.id,"reused":False}
