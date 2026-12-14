from datetime import datetime, timezone
from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field, field_validator

class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    sandbox_order_ref: str
    item_description: str
    amount: Decimal
    currency: str
    shipping_address: str
    fulfillment_status: str

class EvidenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    type: str
    source: str
    title: str
    summary: str
    occurred_at: datetime | None
    address: str | None
    latitude: float | None
    longitude: float | None
    reliability: str
    content_json: dict

class CaseListOut(BaseModel):
    id: str
    title: str
    status: str
    dispute_type: str
    claimant_statement: str
    evidence_count: int
    created_at: datetime
    data_origin: str

class CaseDetailOut(BaseModel):
    id: str
    title: str
    status: str
    dispute_type: str
    claimant_statement: str
    created_at: datetime
    order: OrderOut
    evidence: list[EvidenceOut]
    data_origin: str

class ManualEvidenceCreate(BaseModel):
    type: str = Field(pattern="^(order_record|carrier_event|customer_message|delivery_proof|refund_record|item_condition)$")
    source: str = Field(min_length=1, max_length=120)
    title: str = Field(min_length=1, max_length=255)
    captured_at: datetime
    reliability: str = Field(pattern="^(high|medium|low)$")
    content: dict = Field(default_factory=dict)
    notes: str = Field(default="", max_length=4000)

    @field_validator("captured_at")
    @classmethod
    def captured_at_must_be_timezone_aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            raise ValueError("captured_at must include a timezone")
        return value.astimezone(timezone.utc)

class ManualCaseCreate(BaseModel):
    case_reference: str = Field(pattern="^[A-Za-z0-9_-]{3,40}$")
    customer_claim: str = Field(min_length=1, max_length=4000)
    order_reference: str = Field(min_length=1, max_length=80)
    amount: Decimal = Field(gt=0)
    currency: str = Field(pattern="^[A-Z]{3}$")
    fulfillment_status: str = Field(min_length=1, max_length=80)
    evidence: list[ManualEvidenceCreate] = Field(min_length=1)
    dispute_type: str = "item_not_received"

    @field_validator("dispute_type")
    @classmethod
    def supported_dispute(cls, value):
        if value not in {"item_not_received", "return_request", "exchange_request"}:
            raise ValueError("Supported dispute types are item_not_received, return_request, and exchange_request")
        return value

class AnalysisRequest(BaseModel):
    mode: str = Field(pattern="^(live|sandbox)$")

class TimelineEvent(BaseModel):
    timestamp: datetime | None
    event_type: str
    description: str
    evidence_ids: list[str] = Field(min_length=1)
    confidence: str

class ContradictionOut(BaseModel):
    type: str
    severity: str
    description: str
    evidence_ids: list[str] = Field(min_length=1)
    no_evidence_available: bool = False

class DeterministicAnalysisOut(BaseModel):
    event_timeline: list[TimelineEvent]
    contradictions: list[ContradictionOut]

class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    case_id: str
    actor_type: str
    actor_id: str
    action: str
    payload_json: dict
    created_at: datetime

class AuditLogCreate(BaseModel):
    action: str = Field(min_length=3, max_length=100)
    payload_json: dict = Field(default_factory=dict)

class ReviewCreate(BaseModel):
    analysis_id: int
    decision: str = Field(pattern="^(confirm_for_brief|request_more_evidence|escalate)$")
    notes: str = Field(min_length=1, max_length=4000)

class ReviewOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    analysis_id: int
    reviewer_id: str
    decision: str
    notes: str
    created_at: datetime

class BriefOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    case_id: str
    analysis_id: int
    version: int
    snapshot_json: dict
    confirmed_at: datetime

