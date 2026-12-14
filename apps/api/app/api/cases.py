import os
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload
from ..config import SANDBOX_REVIEWER
from ..database import get_db
from ..models import AgentAnalysis, AgentToolTrace, AuditLog, Case, CaseBrief, CaseReview, Evidence, EvidenceEvent, Order, PolicyDecisionRecord
from ..schemas.agent_output import AgentOutputContract
from ..schemas.cases import AnalysisRequest, AuditLogCreate, AuditLogOut, BriefOut, CaseDetailOut, CaseListOut, DeterministicAnalysisOut, EvidenceOut, ManualCaseCreate, ReviewCreate, ReviewOut
from ..services.rules import build_timeline, find_contradictions
from ..services.agent import OpenAIResponsesProvider, ProviderError, build_context, validate_result
from ..services.imported_tools import ImportedCaseTools
from ..services.sandbox_simulation import SandboxSimulationProvider
from ..services.agent_advice import build_business_advice

router = APIRouter(prefix="/api/cases", tags=["cases"])

@router.get("/analysis-providers")
def analysis_providers():
    sandbox = os.getenv("SANDBOX_MODE", "false").lower() == "true" and os.getenv("ENABLE_SANDBOX_ANALYSIS", "false").lower() == "true" and os.getenv("APP_ENVIRONMENT", "development").lower() != "production"
    return {"live": bool(os.getenv("OPENAI_API_KEY")), "sandbox": sandbox}

def get_case_or_404(case_id: str, db: Session) -> Case:
    case = db.query(Case).options(joinedload(Case.order), joinedload(Case.evidence)).filter(Case.id == case_id).first()
    if not case:
        raise HTTPException(status_code=404, detail="Sandbox case not found")
    return case

@router.get("", response_model=list[CaseListOut])
def list_cases(db: Session = Depends(get_db)):
    rows = db.query(Case, func.count(Evidence.id)).outerjoin(Evidence).group_by(Case.id).order_by(Case.id).all()
    return [CaseListOut(id=case.id, title=case.title, status=case.status, dispute_type=case.dispute_type, claimant_statement=case.claimant_statement, evidence_count=count, created_at=case.created_at, data_origin=case.data_origin) for case, count in rows]

@router.post("", response_model=CaseDetailOut, status_code=status.HTTP_201_CREATED)
def create_manual_case(payload: ManualCaseCreate, db: Session = Depends(get_db)):
    if db.query(Case).filter_by(id=payload.case_reference).first():
        raise HTTPException(status_code=409, detail="Case reference already exists")
    case = Case(id=payload.case_reference, title=f"手动沙盒案件：{payload.case_reference}", status="evidence_ready", dispute_type=payload.dispute_type, claimant_statement=payload.customer_claim, data_origin="manual_sandbox")
    case.order = Order(sandbox_order_ref=payload.order_reference, item_description="手动录入商品", amount=payload.amount, currency=payload.currency, shipping_address="未提供（手动沙盒数据）", fulfillment_status=payload.fulfillment_status)
    db.add(case); db.flush()
    for index, item in enumerate(payload.evidence, start=1):
        evidence = Evidence(id=f"{case.id}-EV-{index:03}", case_id=case.id, type=item.type, source=item.source, title=item.title, summary=item.notes or item.title, occurred_at=item.captured_at, reliability=item.reliability, content_json={"manual_sandbox_data": True, "structured_content": item.content})
        db.add(evidence); db.flush()
        db.add(EvidenceEvent(evidence_id=evidence.id, event_type=item.type, occurred_at=item.captured_at, details_json=item.content))
    db.add(AuditLog(case_id=case.id, actor_type="human_reviewer", actor_id=SANDBOX_REVIEWER, action="manual_sandbox_case_created", payload_json={"evidence_count": len(payload.evidence), "data_origin": "manual_sandbox"}))
    db.commit(); db.refresh(case)
    return case

@router.get("/{case_id}", response_model=CaseDetailOut)
def get_case(case_id: str, db: Session = Depends(get_db)):
    return get_case_or_404(case_id, db)

@router.get("/{case_id}/evidence", response_model=list[EvidenceOut])
def list_evidence(case_id: str, db: Session = Depends(get_db)):
    return get_case_or_404(case_id, db).evidence

@router.get("/{case_id}/evidence/{evidence_id}")
def evidence_detail(case_id: str, evidence_id: str, db: Session = Depends(get_db)):
    """Business-detail view, deliberately scoped to the current Case."""
    get_case_or_404(case_id, db)
    evidence = db.query(Evidence).filter_by(id=evidence_id, case_id=case_id).first()
    if not evidence: raise HTTPException(status_code=404, detail="Evidence material not found for this case")
    content = evidence.content_json or {}
    fields = content.get("structured_content") or content
    origin = "deidentified_demo" if content.get("demo_data") else content.get("imported_record_type") or ("manual_sandbox" if content.get("manual_sandbox_data") else "sandbox_sample")
    return {"id":evidence.id,"case_id":case_id,"type":evidence.type,"source":evidence.source,"title":evidence.title,"summary":evidence.summary,"occurred_at":evidence.occurred_at.isoformat() if evidence.occurred_at else None,"reliability":evidence.reliability,"fields":fields,"technical":{"evidence_id":evidence.id,"raw_type":evidence.type,"data_origin":origin,"record_version":content.get("record_version"),"import_batch_id":content.get("import_batch_id")}}

@router.get("/{case_id}/deterministic-analysis", response_model=DeterministicAnalysisOut)
def deterministic_analysis(case_id: str, db: Session = Depends(get_db)):
    case = get_case_or_404(case_id, db)
    return {"event_timeline": build_timeline(case.evidence), "contradictions": find_contradictions(case)}

@router.get("/{case_id}/communication-drafts")
def communication_drafts(case_id: str, db: Session = Depends(get_db)):
    """Read-only Chinese draft suggestions. No sending integration exists."""
    case = get_case_or_404(case_id, db)
    decision = db.query(PolicyDecisionRecord).filter_by(case_id=case_id).order_by(PolicyDecisionRecord.created_at.desc()).first()
    drafts=[]
    missing = (decision.conditions_missing_json if decision else []) or []
    missing_text = " ".join(str(item.get("condition", "")) for item in missing)
    if "item_condition" in missing_text or (case.dispute_type in {"return_request","exchange_request"} and not any(x.type in {"inspection","item_condition","return_condition"} for x in case.evidence)):
        drafts.append({"audience":"买家","title":"请补充商品状态材料","body":"您好，为核实本次售后申请，请补充商品状态照片或验货记录（请包含商品整体、配件及外包装）。收到后我们将继续人工审核。","basis":"缺少可追溯的商品状态材料，无法确认退换条件。"})
    if case.dispute_type == "item_not_received" and not any(x.type in {"delivery_proof","proof_of_delivery"} for x in case.evidence):
        drafts.append({"audience":"物流承运商","title":"请补充末端配送证明","body":"请协助提供该运单的末端派送扫描、签收方式或投递证明，用于人工核验配送结果。","basis":"当前缺少末端投递或签收核验材料。"})
    if decision and decision.decision == "manual_review_required":
        drafts.append({"audience":"内部审核员","title":"请复核材料冲突","body":"请核对订单、物流、商品状态或政策适用材料中的冲突点，并记录人工审核结论。","basis":"规则判断引擎要求人工复核。"})
    return {"case_id":case_id,"drafts":drafts,"notice":"此功能仅生成草稿，不会自动向客户或外部平台发送消息。"}

@router.post("/{case_id}/agent-analyses", response_model=AgentOutputContract, status_code=status.HTTP_201_CREATED)
def run_agent_analysis(case_id: str, request: AnalysisRequest = AnalysisRequest(mode="live"), db: Session = Depends(get_db)):
    case = get_case_or_404(case_id, db)
    if not case.evidence:
        raise HTTPException(status_code=400, detail="At least one evidence item is required before analysis")
    try:
        version = (db.query(func.max(AgentAnalysis.version)).filter(AgentAnalysis.case_id == case_id).scalar() or 0) + 1
        # The row and its Tool Trace are one transaction: invalid provider output
        # rolls back both, preserving the Phase 2 no-partial-analysis guarantee.
        analysis = AgentAnalysis(case_id=case_id, version=version, provider="pending", model="pending", status="running", result_json={})
        db.add(analysis); db.flush()
        if case.data_origin == "imported_sandbox":
            context = ImportedCaseTools(db, case, analysis.id).run_all()
            allowed_evidence = {item["id"] for item in context["evidence"]}
        else:
            context = build_context(case)
            allowed_evidence = {item.id for item in case.evidence}
        sandbox_allowed = os.getenv("SANDBOX_MODE", "false").lower() == "true" and os.getenv("ENABLE_SANDBOX_ANALYSIS", "false").lower() == "true" and os.getenv("APP_ENVIRONMENT", "development").lower() != "production"
        if request.mode == "sandbox": provider = SandboxSimulationProvider(sandbox_allowed)
        else:
            from app.main import app
            provider = getattr(app.state, "provider", None) or OpenAIResponsesProvider()
        result = AgentOutputContract.model_validate(provider.analyze(context))
        validate_result(result, allowed_evidence)
    except ProviderError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=502, detail=f"Invalid structured model output: {exc}") from exc
    output = result.model_dump(mode="json")
    output["_meta"] = {"provider": provider.name, "generated_at": datetime.now(timezone.utc).isoformat(), "synthetic_analysis": getattr(provider, "synthetic_analysis", False), "analysis_kind":context.get("analysis_kind","case_evidence"), "source_data_versions":context.get("source_data_versions",[])}
    analysis.provider=provider.name; analysis.model=provider.model; analysis.status="completed"; analysis.result_json=output
    db.add(AuditLog(case_id=case_id, actor_type="system", actor_id="agent-orchestrator", action="agent_analysis_generated", payload_json={"schema_version": "1.0", "provider": provider.name, "synthetic_analysis": getattr(provider, "synthetic_analysis", False), "tool_trace_count":db.query(AgentToolTrace).filter_by(analysis_id=analysis.id).count()}))
    case.status = "human_review_required"
    db.commit()
    return result

@router.get("/{case_id}/agent-analyses/latest")
def latest_agent_analysis(case_id: str, db: Session = Depends(get_db)):
    get_case_or_404(case_id, db)
    analysis = db.query(AgentAnalysis).filter_by(case_id=case_id).order_by(AgentAnalysis.id.desc()).first()
    if not analysis: raise HTTPException(status_code=404, detail="No successful AgentAnalysis exists")
    traces=db.query(AgentToolTrace).filter_by(analysis_id=analysis.id).order_by(AgentToolTrace.created_at,AgentToolTrace.id).all()
    decision = db.query(PolicyDecisionRecord).filter_by(case_id=case_id).order_by(PolicyDecisionRecord.created_at.desc(), PolicyDecisionRecord.id.desc()).first()
    return {"id": analysis.id, "result": analysis.result_json, "business_advice": build_business_advice(get_case_or_404(case_id, db), analysis.result_json, decision), "tool_traces":[{"id":trace.id,"tool_name":trace.tool_name,"input_scope":trace.input_scope_json,"returned_imported_records":trace.returned_imported_records_json,"returned_evidence_ids":trace.returned_evidence_ids_json,"created_at":trace.created_at.isoformat()} for trace in traces]}

@router.get("/{case_id}/agent-analyses/{analysis_id}/tool-traces")
def tool_traces(case_id: str, analysis_id: int, db: Session = Depends(get_db)):
    analysis=db.query(AgentAnalysis).filter_by(id=analysis_id,case_id=case_id,status="completed").first()
    if not analysis: raise HTTPException(status_code=404, detail="Completed AgentAnalysis not found")
    return [{"id":trace.id,"tool_name":trace.tool_name,"input_scope":trace.input_scope_json,"returned_imported_records":trace.returned_imported_records_json,"returned_evidence_ids":trace.returned_evidence_ids_json,"created_at":trace.created_at.isoformat()} for trace in db.query(AgentToolTrace).filter_by(analysis_id=analysis.id).order_by(AgentToolTrace.created_at,AgentToolTrace.id)]

def _brief_snapshot(case: Case, analysis: AgentAnalysis, review: CaseReview):
    result = analysis.result_json
    return {"case_summary": result["case_summary"], "evidence_timeline": result["event_timeline"], "evidence_strength": result["evidence_strength"], "contradictions": result["contradictions"], "missing_evidence": result["missing_evidence"], "policy_references": result["policy_references"], "reviewer_decision": review.decision, "reviewer_notes": review.notes, "human_confirmation_timestamp": review.created_at.isoformat(), "limitations": result["limitations"], "evidence_inventory": result["evidence_inventory"], "analysis_id": analysis.id, "source_data_versions":(result.get("_meta") or {}).get("source_data_versions",[])}

@router.post("/{case_id}/reviews", response_model=ReviewOut, status_code=status.HTTP_201_CREATED)
def create_review(case_id: str, payload: ReviewCreate, db: Session = Depends(get_db)):
    case = get_case_or_404(case_id, db)
    analysis = db.query(AgentAnalysis).filter_by(id=payload.analysis_id, case_id=case_id).first()
    if not analysis:
        raise HTTPException(status_code=400, detail="A successful AgentAnalysis for this case is required")
    review = CaseReview(case_id=case_id, analysis_id=analysis.id, reviewer_id=SANDBOX_REVIEWER, decision=payload.decision, notes=payload.notes)
    db.add(review); db.flush()
    if payload.decision == "confirm_for_brief":
        next_version = (db.query(func.max(CaseBrief.version)).filter_by(case_id=case_id).scalar() or 0) + 1
        brief = CaseBrief(case_id=case_id, review_id=review.id, analysis_id=analysis.id, version=next_version, snapshot_json=_brief_snapshot(case, analysis, review), confirmed_at=review.created_at)
        db.add(brief); case.status = "brief_confirmed"
    elif payload.decision == "request_more_evidence":
        case.status = "needs_more_evidence"
    else:
        case.status = "reviewed"
    db.add(AuditLog(case_id=case_id, actor_type="human_reviewer", actor_id=SANDBOX_REVIEWER, action=f"review_{payload.decision}", payload_json={"analysis_id": analysis.id, "review_id": review.id}))
    db.commit(); db.refresh(review)
    return review

@router.get("/{case_id}/briefs", response_model=list[BriefOut])
def list_briefs(case_id: str, db: Session = Depends(get_db)):
    get_case_or_404(case_id, db)
    return db.query(CaseBrief).filter_by(case_id=case_id).order_by(CaseBrief.version).all()

@router.get("/{case_id}/briefs/{brief_id}/export", response_model=BriefOut)
def export_brief(case_id: str, brief_id: int, db: Session = Depends(get_db)):
    brief = db.query(CaseBrief).filter_by(id=brief_id, case_id=case_id).first()
    if not brief: raise HTTPException(status_code=404, detail="Confirmed Case Brief not found")
    return brief

@router.get("/{case_id}/audit-logs", response_model=list[AuditLogOut])
def list_audit_logs(case_id: str, db: Session = Depends(get_db)):
    get_case_or_404(case_id, db)
    return db.query(AuditLog).filter(AuditLog.case_id == case_id).order_by(AuditLog.created_at, AuditLog.id).all()

@router.post("/{case_id}/audit-logs", response_model=AuditLogOut, status_code=status.HTTP_201_CREATED)
def append_audit_log(case_id: str, payload: AuditLogCreate, db: Session = Depends(get_db)):
    get_case_or_404(case_id, db)
    log = AuditLog(case_id=case_id, actor_type="human_reviewer", actor_id=SANDBOX_REVIEWER, action=payload.action, payload_json=payload.payload_json)
    db.add(log)
    db.commit()
    db.refresh(log)
    return log

@router.api_route("/{case_id}/audit-logs/{log_id}", methods=["PUT", "PATCH", "DELETE"], status_code=status.HTTP_405_METHOD_NOT_ALLOWED)
def reject_audit_log_mutation(case_id: str, log_id: int):
    """Audit entries are append-only through this API surface."""
    raise HTTPException(status_code=status.HTTP_405_METHOD_NOT_ALLOWED, detail="Audit logs are append-only")

