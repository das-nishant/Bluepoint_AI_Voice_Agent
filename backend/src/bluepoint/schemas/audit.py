"""Eligibility, consent, and action audit data contracts."""

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field


class EligibilityResult(BaseModel):
    """Outcome of the mandatory pre-call compliance & eligibility gate."""

    eligible: bool
    lead_id: str
    property_id: str
    reasons: list[str] = Field(default_factory=list)
    checked_at: datetime
    audit_event_id: str


class ConsentEventSchema(BaseModel):
    """Audit trail entry for permission, eligibility checks, opt-out, or wrong number."""

    event_id: str
    lead_id: str
    call_id: Optional[str] = None
    event_type: str
    allowed: bool
    reason: str
    permission_source: Optional[str] = None
    permission_version: str = "v1.0"
    channel: str = "voice"
    purpose: str = "property_enquiry_followup"
    status: str
    created_at: datetime


class ActionAuditSchema(BaseModel):
    """Audit trail entry for business actions attempted or completed."""

    action_id: str
    idempotency_key: str
    call_id: Optional[str] = None
    lead_id: str
    action_type: str
    request_payload: dict[str, Any] = Field(default_factory=dict)
    result_status: str
    provider_reference: Optional[str] = None
    error_details: Optional[str] = None
    created_at: datetime
