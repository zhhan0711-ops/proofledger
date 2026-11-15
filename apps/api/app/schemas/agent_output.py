"""Phase 2 contract only; no LLM is invoked in Phase 0/1."""
from pydantic import BaseModel, Field, model_validator

class EvidenceLinkedItem(BaseModel):
    evidence_ids: list[str] = Field(default_factory=list)
    no_evidence_available: bool = False

    @model_validator(mode="after")
    def require_evidence_or_explicit_absence(self):
        if not self.evidence_ids and not self.no_evidence_available:
            raise ValueError("An item must reference evidence_ids or set no_evidence_available=true")
        return self

class EvidenceStrength(EvidenceLinkedItem):
    level: str
    rationale: str

class Contradiction(EvidenceLinkedItem):
    type: str
    description: str
    severity: str

class MissingEvidence(EvidenceLinkedItem):
    item: str
    reason: str
    priority: str

class PolicyReference(EvidenceLinkedItem):
    policy_code: str
    title: str
    relevance: str

class RecommendedNextAction(EvidenceLinkedItem):
    action: str
    reason: str
    requires_human_confirmation: bool = True

class AgentOutputContract(BaseModel):
    case_summary: dict
    event_timeline: list[dict]
    evidence_inventory: list[dict]
    evidence_strength: EvidenceStrength
    contradictions: list[Contradiction]
    missing_evidence: list[MissingEvidence]
    policy_references: list[PolicyReference]
    recommended_next_action: RecommendedNextAction
    human_review_required: bool = True
    limitations: list[str]

    @model_validator(mode="after")
    def require_human_review(self):
        if not self.human_review_required:
            raise ValueError("ProofLedger requires human review for every analysis")
        return self

