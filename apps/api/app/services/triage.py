"""Deterministic, non-executing review triage for imported candidates."""
from datetime import datetime, timezone

TRIAGE_ENGINE_VERSION = "triage-rules-1.0"

def evaluate_candidate(candidate, score, priority: str) -> dict:
    missing = list(score.missing_components_json or [])
    if candidate.status != "active":
        category, action, reasons = "data_resolution", "处理订单、运单或客户关联问题后再进入审核。", ["candidate_not_active"]
    elif missing:
        category, action, reasons = "needs_evidence", "补充缺失审核材料后重新运行规则判断。", ["missing_" + str(item) for item in missing]
    elif score.score >= 80:
        category, action, reasons = "quick_review", "材料和规则结果较清晰，请进入人工确认。", ["evidence_complete"]
    else:
        category, action, reasons = "manual_review", "材料存在需要人工复核的异常或边界条件。", ["evidence_or_linkage_review_required"]
    priority_reasons = ["中优先级：缺少关键审核材料。" if category == "needs_evidence" else "低优先级：材料较完整，可进入人工快速确认。"]
    if priority == "high": priority_reasons = ["高优先级：存在高风险字段或需要优先人工复核。"]
    return {"triage_category":category,"triage_reason_codes":reasons,"suggested_next_action":action,"priority":priority,"priority_reasons":priority_reasons,"evaluated_at":datetime.now(timezone.utc),"rule_engine_version":TRIAGE_ENGINE_VERSION}

def persist_candidate_triage(candidate, score, priority: str) -> dict:
    result = evaluate_candidate(candidate, score, priority)
    candidate.triage_category=result["triage_category"]
    candidate.triage_reason_codes_json=result["triage_reason_codes"]
    candidate.suggested_next_action=result["suggested_next_action"]
    candidate.priority_reasons_json=result["priority_reasons"]
    candidate.evaluated_at=result["evaluated_at"]
    candidate.rule_engine_version=result["rule_engine_version"]
    return result
