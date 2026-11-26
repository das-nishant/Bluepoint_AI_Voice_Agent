"""SQLAlchemy ORM models mapping PRD Section 6 entities."""

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .database import Base


def utcnow() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


class PropertyModel(Base):
    """Approved property fact table."""

    __tablename__ = "properties"

    property_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    property_name: Mapped[str] = mapped_column(String(200), nullable=False)
    city: Mapped[str] = mapped_column(String(100), nullable=False)
    location: Mapped[str] = mapped_column(String(200), nullable=False)
    property_type: Mapped[str] = mapped_column(String(100), nullable=False)
    configurations: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    approved_price_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    approved_price_max: Mapped[int | None] = mapped_column(Integer, nullable=True)
    currency: Mapped[str] = mapped_column(String(8), default="INR")
    price_unit: Mapped[str] = mapped_column(String(32), default="total_inr")
    price_verification_status: Mapped[str] = mapped_column(String(32), default="VERIFIED")
    amenities: Mapped[list[str]] = mapped_column(JSON, default=list)
    possession_info: Mapped[str | None] = mapped_column(String(255), nullable=True)
    possession_verification_status: Mapped[str] = mapped_column(String(32), default="UNVERIFIED")
    availability_status: Mapped[str] = mapped_column(String(32), default="UNVERIFIED")
    availability_note: Mapped[str | None] = mapped_column(String(255), nullable=True)
    legal_registration_facts: Mapped[str | None] = mapped_column(Text, nullable=True)
    legal_verification_status: Mapped[str] = mapped_column(String(32), default="UNVERIFIED")
    authorized_offers: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    highlights: Mapped[list[str]] = mapped_column(JSON, default=list)
    source_reference: Mapped[str] = mapped_column(String(255), nullable=False)
    last_verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    data_status: Mapped[str] = mapped_column(String(32), default="ACTIVE")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class LeadModel(Base):
    """Prospective buyer lead and qualification state."""

    __tablename__ = "leads"

    lead_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    customer_name: Mapped[str] = mapped_column(String(200), nullable=False)
    phone: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    property_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("properties.property_id"), index=True, nullable=False
    )
    preferred_language: Mapped[str] = mapped_column(String(16), default="en")
    enquiry_source: Mapped[str] = mapped_column(String(100), nullable=False)
    enquiry_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    contact_permission_status: Mapped[str] = mapped_column(String(32), nullable=False)
    permission_source: Mapped[str | None] = mapped_column(String(120), nullable=True)
    permission_timestamp: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    do_not_call: Mapped[bool] = mapped_column(Boolean, default=False)
    wrong_number_flagged: Mapped[bool] = mapped_column(Boolean, default=False)
    budget_min: Mapped[int | None] = mapped_column(Integer, nullable=True)
    budget_max: Mapped[int | None] = mapped_column(Integer, nullable=True)
    budget_currency: Mapped[str] = mapped_column(String(8), default="INR")
    preferred_configuration: Mapped[str | None] = mapped_column(String(64), nullable=True)
    preferred_location: Mapped[str | None] = mapped_column(String(200), nullable=True)
    purchase_timeline: Mapped[str | None] = mapped_column(String(120), nullable=True)
    purchase_intent: Mapped[str] = mapped_column(String(32), default="UNKNOWN")
    financing_preference: Mapped[str | None] = mapped_column(String(120), nullable=True)
    site_visit_interest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    decision_context: Mapped[str | None] = mapped_column(String(200), nullable=True)
    lead_status: Mapped[str] = mapped_column(String(64), default="NEW")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class SuppressionEntryModel(Base):
    """Durable phone-number suppression / Do Not Call registry outside the LLM."""

    __tablename__ = "suppressions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    phone: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    lead_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    reason: Mapped[str] = mapped_column(String(120), nullable=False)
    source: Mapped[str] = mapped_column(String(100), nullable=False)
    call_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CallModel(Base):
    """Outbound call records and Appendix A structured outcomes."""

    __tablename__ = "calls"

    call_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    lead_id: Mapped[str] = mapped_column(String(64), ForeignKey("leads.lead_id"), index=True, nullable=False)
    property_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("properties.property_id"), index=True, nullable=False
    )
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    provider_call_id: Mapped[str | None] = mapped_column(String(128), index=True, nullable=True)
    agent_version: Mapped[str] = mapped_column(String(32), nullable=False)
    correlation_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    duration_seconds: Mapped[int] = mapped_column(Integer, default=0)
    call_status: Mapped[str] = mapped_column(String(64), default="INITIATED")
    outcome: Mapped[str | None] = mapped_column(String(64), nullable=True)
    fit_assessment: Mapped[str] = mapped_column(String(32), default="UNKNOWN")
    transcript_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    transcript_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    recording_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    extracted_qualification: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    customer_concerns: Mapped[list[str]] = mapped_column(JSON, default=list)
    action_results: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    guardrail_events: Mapped[list[str]] = mapped_column(JSON, default=list)
    do_not_call: Mapped[bool] = mapped_column(Boolean, default=False)
    human_follow_up_required: Mapped[bool] = mapped_column(Boolean, default=False)
    failure_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)


class ActionAuditModel(Base):
    """Idempotent audit log of every site visit, follow-up, DNC, or escalation action."""

    __tablename__ = "action_audits"
    __table_args__ = (UniqueConstraint("action_type", "idempotency_key", name="uq_action_idempotency"),)

    action_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    call_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    lead_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    action_type: Mapped[str] = mapped_column(String(64), nullable=False)
    request_payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    result_status: Mapped[str] = mapped_column(String(32), nullable=False)
    provider_reference: Mapped[str | None] = mapped_column(String(128), nullable=True)
    spoken_guidance: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_details: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ConsentAuditModel(Base):
    """Compliance audit trail for eligibility gates, consent, opt-outs, and wrong-number events."""

    __tablename__ = "consent_audits"

    event_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    lead_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    call_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    allowed: Mapped[bool] = mapped_column(Boolean, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    permission_source: Mapped[str | None] = mapped_column(String(120), nullable=True)
    permission_version: Mapped[str] = mapped_column(String(32), default="v1.0")
    channel: Mapped[str] = mapped_column(String(32), default="voice")
    purpose: Mapped[str] = mapped_column(String(100), default="property_enquiry_followup")
    status: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AgentVersionModel(Base):
    """Persisted agent configuration versions supporting export/import and rollback."""

    __tablename__ = "agent_versions"

    agent_version: Mapped[str] = mapped_column(String(32), primary_key=True)
    agent_id: Mapped[str] = mapped_column(String(64), nullable=False)
    agent_name: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE")
    changelog: Mapped[str] = mapped_column(Text, nullable=False)
    config_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
