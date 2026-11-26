"""Business action contracts with explicit idempotency and status separation."""

from datetime import datetime
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field


class ActionType(str, Enum):
    """Authorized downstream actions supported by Bluepoint AI."""

    SITE_VISIT_REQUEST = "site_visit_request"
    FOLLOW_UP_TASK = "follow_up_task"
    DO_NOT_CALL = "do_not_call"
    HUMAN_ESCALATION = "human_escalation"


class ActionStatus(str, Enum):
    """Explicit separation between REQUESTED, CONFIRMED, FAILED, and RECORDED."""

    REQUESTED = "REQUESTED"
    CONFIRMED = "CONFIRMED"
    FAILED = "FAILED"
    RECORDED = "RECORDED"


class ActionResultItem(BaseModel):
    """Compact action result embedded inside CallOutcomeSchema (Appendix A)."""

    type: ActionType
    status: ActionStatus
    reference: Optional[str] = None
    message: Optional[str] = None


class SiteVisitRequest(BaseModel):
    """Creates a site visit request (REQUESTED unless live calendar confirms)."""

    lead_id: str
    call_id: Optional[str] = None
    property_id: str
    preferred_date: Optional[str] = None
    preferred_slot: Optional[str] = None
    notes: Optional[str] = None
    customer_confirmed: bool = True
    idempotency_key: str = Field(..., min_length=4)
    simulate_failure: bool = False


class FollowUpRequest(BaseModel):
    """Creates a customer-agreed follow-up task."""

    lead_id: str
    call_id: Optional[str] = None
    scheduled_for: Optional[str] = None
    topic: str = Field(..., min_length=2)
    channel: str = Field(default="phone")
    customer_agreed: bool = True
    idempotency_key: str = Field(..., min_length=4)
    simulate_failure: bool = False


class DoNotCallRequest(BaseModel):
    """Hard opt-out suppression event."""

    lead_id: str
    call_id: Optional[str] = None
    phone: Optional[str] = None
    reason: str = Field(default="customer_requested_opt_out")
    source: str = Field(default="voice_call")
    wrong_number: bool = False
    idempotency_key: Optional[str] = None


class HumanEscalationRequest(BaseModel):
    """Escalates complex, sensitive, disputed, or failed-action cases to human sales."""

    lead_id: str
    call_id: Optional[str] = None
    reason: str = Field(..., min_length=3)
    concerns: list[str] = Field(default_factory=list)
    idempotency_key: Optional[str] = None


class ActionResponse(BaseModel):
    """Authoritative response from action service."""

    action_id: str
    idempotency_key: str
    action_type: ActionType
    status: ActionStatus
    reference: Optional[str] = None
    spoken_guidance: str
    idempotent_replay: bool = False
    error_details: Optional[str] = None
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
