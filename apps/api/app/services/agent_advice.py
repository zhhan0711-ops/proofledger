"""Business-facing, read-only presentation of Agent findings and policy decisions."""

from ..models import Case, Evidence, PolicyDecisionRecord


MATERIAL_NAMES = {
    "order_record": "订单与履约记录", "refund_record": "退款/售后申请记录",
    "shipment_event": "物流轨迹记录", "carrier_status": "物流轨迹记录",
    "delivery_proof": "签收或投递证明", "proof_of_delivery": "签收或投递证明",
    "customer_message": "用户沟通记录", "customer_statement": "用户沟通记录",
    "item_condition": "商品状态照片", "inspection": "商品验货记录",
    "return_condition": "退回商品检查记录", "inventory_snapshot": "库存快照",
}
IMPACT_NAMES = {
    "last_mile_delivery_confirmation": "末端投递或签收核验",
    "item_condition_evidence": "商品状态是否符合退换条件",
    "exchange_inventory_snapshot": "换货目标规格库存",
    "fresh_exchange_inventory_snapshot": "库存快照新鲜度",
    "order_item": "订单商品归属",
    "applicable_policy": "适用退换货政策",
}


def material_name(evidence: Evidence) -> str:
    return MATERIAL_NAMES.get(evidence.type, "审核材料")


def _decision_conclusion(record: PolicyDecisionRecord | None, agent_result: dict) -> tuple[str, str]:
    if not record:
        if agent_result.get("contradictions"):
            return "发现材料冲突，建议人工复核", "Agent 发现材料之间存在需要人工判断的差异；尚未生成资格判断记录。"
        if agent_result.get("missing_evidence"):
            return "证据不足，暂不建议直接处理", "当前材料仍不足以支持完整审核，请先补充缺失材料。"
        return "材料已整理，建议运行资格判断", "Agent 已完成材料整理；资格结论仍须由规则判断引擎生成。"
    mapping = {
        "insufficient_evidence": ("证据不足，暂不建议确认退换货资格", "规则判断引擎缺少支持资格条件所需的可追溯材料。"),
        "manual_review_required": ("发现材料冲突，建议人工复核", "规则判断引擎发现需由人工判断的冲突或例外。"),
        "eligible": ("材料齐全，建议进入人工确认", "规则判断引擎显示条件已满足，但仍不得自动执行退款、换货或库存操作。"),
        "ineligible": ("当前不符合资格，建议进入人工确认", "规则判断引擎已列出不满足的政策条件；结论仍需人工确认。"),
    }
    return mapping.get(record.decision, ("等待人工审核", "资格判断记录需要人工核对。"))


def build_business_advice(case: Case, agent_result: dict, decision: PolicyDecisionRecord | None) -> dict:
    """Return display data only. This function never creates or changes a decision."""
    evidence_by_id = {item.id: item for item in case.evidence}
    conclusion, detail = _decision_conclusion(decision, agent_result)
    facts = []
    for item in list(case.evidence)[:5]:
        facts.append({"text": item.summary, "material_name": material_name(item), "evidence_ids": [item.id]})
    issues = []
    if decision:
        for missing in decision.conditions_missing_json or []:
            condition = missing.get("condition", "资格判断条件")
            issues.append({"title": "缺少审核材料", "reason": missing.get("reason", "缺少支持该资格条件的材料。"), "impact": IMPACT_NAMES.get(condition, "资格判断条件"), "evidence_ids": []})
        for clause in decision.clause_results_json or []:
            if clause.get("outcome") in {"not_met", "missing", "manual_review_required"}:
                issues.append({"title": "规则条件需要处理", "reason": clause.get("detail", "该政策条件尚未满足或需要人工判断。"), "impact": clause.get("policy_clause", "政策条款"), "evidence_ids": clause.get("evidence_ids", [])})
    for conflict in agent_result.get("contradictions", []):
        issues.append({"title": "材料存在冲突", "reason": conflict.get("description", "材料之间存在需要人工复核的差异。"), "impact": "需要人工审核", "evidence_ids": conflict.get("evidence_ids", [])})
    for missing in agent_result.get("missing_evidence", []):
        condition = missing.get("item", "资格判断条件")
        issues.append({"title": "缺失材料", "reason": missing.get("reason", "缺少必要审核材料。"), "impact": IMPACT_NAMES.get(condition, "资格判断条件"), "evidence_ids": missing.get("evidence_ids", [])})
    deduped = []
    seen = set()
    for issue in issues:
        # The Agent can only point to materials owned by this Case. Unknown IDs
        # are discarded rather than exposed in a business-facing explanation.
        issue["evidence_ids"] = [evidence_id for evidence_id in issue.get("evidence_ids", []) if evidence_id in evidence_by_id]
        key = (issue["title"], issue["reason"])
        if key not in seen:
            seen.add(key); deduped.append(issue)
    if decision and decision.decision == "insufficient_evidence":
        actions = [{"label": "补充缺失材料", "target": "#case-materials"}, {"label": "重新运行资格判断", "target": "#eligibility-decision"}]
    elif decision and decision.decision == "manual_review_required":
        actions = [{"label": "查看关联材料", "target": "#case-materials"}, {"label": "进入人工审核", "target": "#review-workspace"}]
    elif decision and decision.decision in {"eligible", "ineligible"}:
        actions = [{"label": "记录人工审核", "target": "#review-workspace"}, {"label": "查看资格判断", "target": "#eligibility-decision"}]
    else:
        actions = [{"label": "补充审核材料", "target": "#case-materials"}, {"label": "运行资格判断", "target": "#eligibility-decision"}]
    referenced_ids = sorted({evidence_id for group in facts + deduped for evidence_id in group.get("evidence_ids", []) if evidence_id in evidence_by_id})
    return {
        "conclusion": conclusion, "conclusion_detail": detail, "policy_decision": decision.decision if decision else None,
        "facts": facts, "issues": deduped[:5], "next_actions": actions[:3],
        "basis": [{"name": material_name(evidence_by_id[eid]), "summary": evidence_by_id[eid].summary, "evidence_ids": [eid]} for eid in referenced_ids],
        "technical": {"policy_decision_id": decision.id if decision else None, "policy_selection_basis": decision.policy_selection_basis if decision else None, "agent_evidence_ids": referenced_ids, "agent_provider": (agent_result.get("_meta") or {}).get("provider"), "agent_version": (agent_result.get("_meta") or {}).get("analysis_kind")},
    }
