"""Call lifecycle and Appendix A structured outcome schemas."""

from datetime import datetime
from enum import Enum
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

from .actions import ActionResultItem
from .lead import LeadOutcome, QualificationData
from .property import FitAssessment


class CallStatus(str, Enum):
    """Technical call transport/lifecycle state."""

    INITIATED = "INITIATED"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    TERMINATED_OPT_OUT = "TERMINATED_OPT_OUT"
    TERMINATED_WRONG_NUMBER = "TERMINATED_WRONG_NUMBER"
    NO_ANSWER = "NO_ANSWER"
    FAILED = "FAILED"


class TranscriptTurn(BaseModel):
    """Single spoken turn in a simulated or live call."""

    role: str = Field(..., pattern=r"^(agent|customer|tool|system)$")
    text: str
    timestamp: Optional[str] = None
    language: str = "en"
    tool_calls: list[dict[str, Any]] = Field(default_factory=list)
    guardrail_flags: list[str] = Field(default_factory=list)


class CallInitiateRequest(BaseModel):
    """Request to validate eligibility and initiate an outbound call."""

    lead_id: str
    agent_version: Optional[str] = None
    provider: Optional[Literal["local_sim", "callkaro"]] = None
    scenario_id: Optional[str] = None
    customer_script: list[str] = Field(default_factory=list)
    simulate_action_failure: bool = False
    simulate_no_answer: bool = False


class CallOutcomeSchema(BaseModel):
    """Structured call outcome contract matching PRD Appendix A."""

    call_id: str
    lead_id: str
    property_id: str
    agent_version: str
    call_status: CallStatus
    outcome: LeadOutcome
    fit_assessment: FitAssessment = FitAssessment.UNKNOWN
    qualification: QualificationData
    customer_concerns: list[str] = Field(default_factory=list)
    actions: list[ActionResultItem] = Field(default_factory=list)
    do_not_call: bool = False
    summary: str = Field(..., min_length=10)
    human_follow_up_required: bool = False
    failure_reason: Optional[str] = None
    transcript_reference: Optional[str] = None
    recording_reference: Optional[str] = None
    guardrail_events: list[str] = Field(default_factory=list)


class CallInitiateResponse(BaseModel):
    """Response returned when initiating a call via VoiceProviderAdapter."""

    call_id: str
    lead_id: str
    property_id: str
    provider: str
    provider_call_id: Optional[str] = None
    correlation_id: str
    call_status: CallStatus
    outcome: Optional[CallOutcomeSchema] = None
    transcript: list[TranscriptTurn] = Field(default_factory=list)


class CallRecordRead(BaseModel):
    """Full stored call record for API inspection."""

    call_id: str
    lead_id: str
    property_id: str
    provider: str
    provider_call_id: Optional[str] = None
    agent_version: str
    correlation_id: str
    started_at: datetime
    ended_at: Optional[datetime] = None
    duration_seconds: int = 0
    call_status: CallStatus
    outcome: Optional[LeadOutcome] = None
    fit_assessment: FitAssessment = FitAssessment.UNKNOWN
    transcript: list[TranscriptTurn] = Field(default_factory=list)
    transcript_reference: Optional[str] = None
    recording_reference: Optional[str] = None
    summary: Optional[str] = None
    qualification: Optional[QualificationData] = None
    customer_concerns: list[str] = Field(default_factory=list)
    actions: list[ActionResultItem] = Field(default_factory=list)
    guardrail_events: list[str] = Field(default_factory=list)
    do_not_call: bool = False
    human_follow_up_required: bool = False
    failure_reason: Optional[str] = None
