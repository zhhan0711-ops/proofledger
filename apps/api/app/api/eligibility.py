from datetime import datetime, timezone
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.orm import Session

from ..database import get_db
from ..config import SANDBOX_REVIEWER
from ..models import AuditLog, Case, Evidence, OrderItem, PolicyDecisionRecord, ReturnExchangeRequest
from ..services.eligibility import persist_decision
from ..services.eligibility_tools import EligibilityTools

router = APIRouter(prefix="/api/cases", tags=["eligibility"])


class EligibilityDecisionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    case_id: str
    request_id: str
    policy_id: str | None
    policy_code: str | None
    policy_version: int | None
    policy_selection_basis: str
    decision: str
    conditions_met_json: list
    conditions_missing_json: list
    evidence_ids_json: list[str]
    clause_results_json: list
    next_action: str
    explanation: str
    inventory_snapshot_id: str | None
    inventory_freshness_json: dict | None
    engine_version: str
    human_confirmation_required: bool
    human_confirmation_status: str
    supersedes_id: str | None
    created_at: datetime


class OrderItemCreate(BaseModel):
    sku: str = Field(min_length=1, max_length=120)
    product_name: str = Field(min_length=1, max_length=255)
    quantity: int = Field(gt=0)
    unit_price: float = Field(ge=0)
    purchased_at: datetime
    final_sale: bool = False
    returnable: bool = True
    variant_attributes_json: dict = Field(default_factory=dict)

    @field_validator("purchased_at")
    @classmethod
    def aware_purchase_time(cls, value: datetime) -> datetime:
        if value.tzinfo is None: raise ValueError("purchased_at must include a timezone")
        return value.astimezone(timezone.utc)


class OrderItemOut(OrderItemCreate):
    model_config = ConfigDict(from_attributes=True)
    id: str


class ReturnExchangeRequestCreate(BaseModel):
    order_item_id: str
    request_type: str = Field(pattern="^(return|exchange)$")
    reason_code: str = Field(min_length=1, max_length=80)
    requested_at: datetime
    requested_quantity: int = Field(gt=0)
    requested_variant_json: dict | None = None
    item_condition_statement: str | None = Field(default=None, max_length=4000)
    condition_evidence_ids_json: list[str] = Field(default_factory=list)

    @field_validator("requested_at")
    @classmethod
    def aware_requested_time(cls, value: datetime) -> datetime:
        if value.tzinfo is None: raise ValueError("requested_at must include a timezone")
        return value.astimezone(timezone.utc)


class ReturnExchangeRequestOut(ReturnExchangeRequestCreate):
    model_config = ConfigDict(from_attributes=True)
    id: str
    case_id: str
    status: str


class HumanConfirmation(BaseModel):
    action: str = Field(pattern="^(confirm|return_for_evidence|escalate)$")
    notes: str = Field(min_length=1, max_length=4000)


@router.post("/{case_id}/eligibility-decisions", response_model=EligibilityDecisionOut, status_code=status.HTTP_201_CREATED)
def create_eligibility_decision(case_id: str, request_id: str, db: Session = Depends(get_db)):
    if not db.get(Case, case_id):
        raise HTTPException(status_code=404, detail="Sandbox case not found")
    request = db.get(ReturnExchangeRequest, request_id)
    if not request or request.case_id != case_id:
        raise HTTPException(status_code=404, detail="Return or exchange request not found for this case")
    record = persist_decision(db, request)
    db.commit()
    db.refresh(record)
    return record


@router.get("/{case_id}/eligibility-decisions", response_model=list[EligibilityDecisionOut])
def list_eligibility_decisions(case_id: str, db: Session = Depends(get_db)):
    if not db.get(Case, case_id):
        raise HTTPException(status_code=404, detail="Sandbox case not found")
    return db.query(PolicyDecisionRecord).filter_by(case_id=case_id).order_by(PolicyDecisionRecord.created_at, PolicyDecisionRecord.id).all()


@router.get("/{case_id}/order-items", response_model=list[OrderItemOut])
def list_order_items(case_id: str, db: Session = Depends(get_db)):
    case = db.get(Case, case_id)
    if not case: raise HTTPException(status_code=404, detail="Sandbox case not found")
    return db.query(OrderItem).filter_by(order_id=case.order.id).order_by(OrderItem.id).all()


@router.post("/{case_id}/order-items", response_model=OrderItemOut, status_code=status.HTTP_201_CREATED)
def create_order_item(case_id: str, payload: OrderItemCreate, db: Session = Depends(get_db)):
    case = db.get(Case, case_id)
    if not case: raise HTTPException(status_code=404, detail="Sandbox case not found")
    item = OrderItem(id=f"OI-{uuid4().hex}", order_id=case.order.id, **payload.model_dump())
    db.add(item); db.add(AuditLog(case_id=case_id, actor_type="human_reviewer", actor_id=SANDBOX_REVIEWER, action="return_exchange_order_item_created", payload_json={"order_item_id": item.id, "sku": item.sku}))
    db.commit(); db.refresh(item)
    return item


@router.get("/{case_id}/return-exchange-requests", response_model=list[ReturnExchangeRequestOut])
def list_return_exchange_requests(case_id: str, db: Session = Depends(get_db)):
    if not db.get(Case, case_id): raise HTTPException(status_code=404, detail="Sandbox case not found")
    return db.query(ReturnExchangeRequest).filter_by(case_id=case_id).order_by(ReturnExchangeRequest.created_at, ReturnExchangeRequest.id).all()


@router.post("/{case_id}/return-exchange-requests", response_model=ReturnExchangeRequestOut, status_code=status.HTTP_201_CREATED)
def create_return_exchange_request(case_id: str, payload: ReturnExchangeRequestCreate, db: Session = Depends(get_db)):
    if not db.get(Case, case_id): raise HTTPException(status_code=404, detail="Sandbox case not found")
    item = db.get(OrderItem, payload.order_item_id)
    if not item or item.order.case_id != case_id:
        raise HTTPException(status_code=422, detail={"field":"order_item_id", "reason":"Selected Order Item must belong to the current Case."})
    allowed_condition_types = {"item_condition", "condition_photo", "inspection", "return_condition"}
    if payload.condition_evidence_ids_json:
        evidence = db.query(Evidence).filter(Evidence.id.in_(payload.condition_evidence_ids_json)).all()
        evidence_by_id = {item.id: item for item in evidence}
        for evidence_id in payload.condition_evidence_ids_json:
            item_evidence = evidence_by_id.get(evidence_id)
            if not item_evidence or item_evidence.case_id != case_id:
                raise HTTPException(status_code=422, detail={"field":"condition_evidence_ids_json", "reason":f"Evidence {evidence_id} must belong to the current Case."})
            if item_evidence.type not in allowed_condition_types:
                raise HTTPException(status_code=422, detail={"field":"condition_evidence_ids_json", "reason":f"Evidence {evidence_id} is not item-condition photo, inspection, or return-condition evidence."})
    request = ReturnExchangeRequest(id=f"RER-{uuid4().hex}", case_id=case_id, **payload.model_dump())
    db.add(request); db.add(AuditLog(case_id=case_id, actor_type="human_reviewer", actor_id=SANDBOX_REVIEWER, action="return_exchange_request_created", payload_json={"request_id": request.id, "request_type": request.request_type}))
    db.commit(); db.refresh(request)
    return request


@router.get("/{case_id}/eligibility-decisions/{decision_id}/agent-explanation")
def agent_explanation(case_id: str, decision_id: str, db: Session = Depends(get_db)):
    record = db.get(PolicyDecisionRecord, decision_id)
    if not record or record.case_id != case_id: raise HTTPException(status_code=404, detail="Eligibility decision not found")
    case, request = db.get(Case, case_id), db.get(ReturnExchangeRequest, record.request_id)
    tools = EligibilityTools(db, case, request, record)
    explanation = tools.build_eligibility_explanation()
    explanation["tool_results"] = {
        "get_order_items": tools.get_order_items(),
        "get_delivery_status": tools.get_delivery_status(),
        "get_return_policy": tools.get_return_policy(),
        "get_item_condition_evidence": tools.get_item_condition_evidence(),
        "check_exchange_inventory": tools.check_exchange_inventory(),
    }
    return explanation


@router.post("/{case_id}/eligibility-decisions/{decision_id}/human-confirmations", response_model=EligibilityDecisionOut)
def human_confirmation(case_id: str, decision_id: str, payload: HumanConfirmation, db: Session = Depends(get_db)):
    record = db.get(PolicyDecisionRecord, decision_id)
    if not record or record.case_id != case_id: raise HTTPException(status_code=404, detail="Eligibility decision not found")
    record.human_confirmation_status = {"confirm":"confirmed", "return_for_evidence":"returned_for_evidence", "escalate":"escalated"}[payload.action]
    db.add(AuditLog(case_id=case_id, actor_type="human_reviewer", actor_id=SANDBOX_REVIEWER, action=f"eligibility_{payload.action}", payload_json={"decision_id": record.id, "notes": payload.notes, "business_action": "none"}))
    db.commit(); db.refresh(record)
    return record
