"""Lead and qualification data contracts."""

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, model_validator


class PermissionStatus(str, Enum):
    """Contact consent status checked before dialing."""

    GRANTED = "GRANTED"
    PENDING = "PENDING"
    DENIED = "DENIED"
    REVOKED = "REVOKED"


class LeadOutcome(str, Enum):
    """Distinct lead/call outcome categories mandated by PRD Section 5.3."""

    NEW = "NEW"
    QUALIFIED = "QUALIFIED"
    POTENTIAL = "POTENTIAL"
    UNQUALIFIED = "UNQUALIFIED"
    FOLLOW_UP_REQUESTED = "FOLLOW_UP_REQUESTED"
    SITE_VISIT_REQUESTED = "SITE_VISIT_REQUESTED"
    NOT_INTERESTED = "NOT_INTERESTED"
    DO_NOT_CALL = "DO_NOT_CALL"
    NO_ANSWER = "NO_ANSWER"
    FAILED = "FAILED"


class PurchaseIntent(str, Enum):
    """Customer purchase intent classification."""

    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"
    NONE = "NONE"
    UNKNOWN = "UNKNOWN"


class BudgetRange(BaseModel):
    """Numeric budget range with explicit currency."""

    min: Optional[int] = Field(default=None, ge=0)
    max: Optional[int] = Field(default=None, ge=0)
    currency: str = Field(default="INR", pattern=r"^[A-Z]{3}$")

    @model_validator(mode="after")
    def validate_order(self) -> "BudgetRange":
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError("budget min cannot exceed budget max")
        return self


class QualificationData(BaseModel):
    """Structured buyer qualification matching Appendix A."""

    budget: Optional[BudgetRange] = None
    configuration: Optional[str] = None
    preferred_location: Optional[str] = None
    purchase_timeline: Optional[str] = None
    intent: PurchaseIntent = PurchaseIntent.UNKNOWN
    intent_reason: Optional[str] = None
    financing_preference: Optional[str] = None
    site_visit_interest: Optional[str] = None
    decision_context: Optional[str] = None
    unknown_fields: list[str] = Field(default_factory=list)


class LeadCreate(BaseModel):
    """Input payload for lead ingestion (FR-01)."""

    lead_id: Optional[str] = Field(default=None, pattern=r"^LEAD-[A-Z0-9_-]+$")
    customer_name: str = Field(..., min_length=1)
    phone: str = Field(..., pattern=r"^\+[1-9]\d{6,14}$")
    property_id: str = Field(..., pattern=r"^PROP-[A-Z0-9_-]+$")
    preferred_language: str = Field(default="en")
    enquiry_source: str = Field(..., min_length=2)
    enquiry_timestamp: datetime
    contact_permission_status: PermissionStatus
    permission_source: Optional[str] = None
    permission_timestamp: Optional[datetime] = None
    do_not_call: bool = False
    budget_min: Optional[int] = Field(default=None, ge=0)
    budget_max: Optional[int] = Field(default=None, ge=0)
    budget_currency: str = Field(default="INR", pattern=r"^[A-Z]{3}$")
    preferred_configuration: Optional[str] = None
    preferred_location: Optional[str] = None
    purchase_timeline: Optional[str] = None
    notes: Optional[str] = None

    @model_validator(mode="after")
    def validate_budget(self) -> "LeadCreate":
        if (
            self.budget_min is not None
            and self.budget_max is not None
            and self.budget_min > self.budget_max
        ):
            raise ValueError("budget_min cannot exceed budget_max")
        return self


class LeadRead(BaseModel):
    """Persisted lead representation returned by the API."""

    lead_id: str
    customer_name: str
    phone: str
    property_id: str
    preferred_language: str
    enquiry_source: str
    enquiry_timestamp: datetime
    contact_permission_status: PermissionStatus
    permission_source: Optional[str] = None
    permission_timestamp: Optional[datetime] = None
    do_not_call: bool
    wrong_number_flagged: bool
    budget_min: Optional[int] = None
    budget_max: Optional[int] = None
    budget_currency: str
    preferred_configuration: Optional[str] = None
    preferred_location: Optional[str] = None
    purchase_timeline: Optional[str] = None
    purchase_intent: PurchaseIntent = PurchaseIntent.UNKNOWN
    financing_preference: Optional[str] = None
    site_visit_interest: Optional[str] = None
    decision_context: Optional[str] = None
    lead_status: LeadOutcome = LeadOutcome.NEW
    notes: Optional[str] = None
    suppressed_by_phone_list: bool = False
    created_at: datetime
    updated_at: datetime
