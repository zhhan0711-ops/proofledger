"""Safe, deterministic Sandbox-only analysis; never calls an external service."""
from datetime import datetime, timezone
from ..schemas.agent_output import AgentOutputContract
from .agent import ProviderUnavailable

class SandboxSimulationProvider:
    name = "sandbox_simulation"
    model = "deterministic-sandbox-v1"
    synthetic_analysis = True
    def __init__(self, enabled: bool):
        if not enabled: raise ProviderUnavailable("Sandbox Analysis is unavailable in this environment")
    def analyze(self, context: dict) -> AgentOutputContract:
        evidence=context["evidence"]; ids=[item["id"] for item in evidence]
        contradictions=context["deterministic_contradictions"]
        if contradictions:
            level="contradictory"; strength_ids=sorted({i for item in contradictions for i in item["evidence_ids"]})
            missing=[]; action="请求补充承运商调查材料"; reason="确定性规则检测到相互矛盾的证据。"
        elif any(item["type"] in {"proof_of_delivery","delivery_proof"} for item in evidence):
            level="strong"; strength_ids=ids; missing=[]; action="由人工核验证据后处理"; reason="存在可追溯的投递证明。"
        else:
            level="insufficient"; strength_ids=ids; missing=[{"item":"last_mile_delivery_confirmation","reason":"未提供末端投递扫描、签名或投递照片。","priority":"high","evidence_ids":[],"no_evidence_available":True}]; action="要求补充末端投递证据"; reason="现有证据不足以确认投递结果。"
        summary="基于受控工具返回的导入 Sandbox 数据生成的确定性模拟分析。" if context.get("analysis_kind")=="imported_sandbox_deterministic" else "基于当前 Sandbox 案件证据生成的确定性模拟分析。"
        return AgentOutputContract.model_validate({"case_summary":{"case_id":context["case_id"],"summary":summary},"event_timeline":context["deterministic_timeline"],"evidence_inventory":evidence,"evidence_strength":{"level":level,"rationale":reason,"evidence_ids":strength_ids},"contradictions":[{"type":x["type"],"description":x["description"],"severity":x["severity"],"evidence_ids":x["evidence_ids"]} for x in contradictions],"missing_evidence":missing,"policy_references":[{"policy_code":"POLICY-NRD-001","title":"未收到商品审核","relevance":"Sandbox 模拟政策","evidence_ids":[],"no_evidence_available":True}],"recommended_next_action":{"action":action,"reason":reason,"requires_human_confirmation":True,"evidence_ids":strength_ids[:1] or ids[:1]},"human_review_required":True,"limitations":["Sandbox deterministic analysis; it is not a real AI, logistics, payment, refund, denial, or penalty decision."]})
