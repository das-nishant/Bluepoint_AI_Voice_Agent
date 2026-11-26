"""Property data contracts enforcing explicit verification and numeric pricing."""

from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, model_validator


class VerificationStatus(str, Enum):
    """Explicitly distinguishes verified facts from unknown/unverified/unavailable ones."""

    VERIFIED = "VERIFIED"
    UNVERIFIED = "UNVERIFIED"
    UNAVAILABLE = "UNAVAILABLE"
    UNKNOWN = "UNKNOWN"


class DataStatus(str, Enum):
    """Operational freshness state of a property record."""

    ACTIVE = "ACTIVE"
    STALE = "STALE"
    ARCHIVED = "ARCHIVED"


class AvailabilityStatus(str, Enum):
    """Inventory status without guessing unit counts."""

    AVAILABLE = "AVAILABLE"
    LIMITED_VERIFIED = "LIMITED_VERIFIED"
    WAITLIST = "WAITLIST"
    SOLD_OUT = "SOLD_OUT"
    UNVERIFIED = "UNVERIFIED"


class FitAssessment(str, Enum):
    """Result of comparing buyer needs against verified property data."""

    SUITABLE = "SUITABLE"
    POTENTIALLY_SUITABLE = "POTENTIALLY_SUITABLE"
    UNSUITABLE = "UNSUITABLE"
    UNKNOWN = "UNKNOWN"


class ConfigurationSpec(BaseModel):
    """Verified configuration pricing and area specification."""

    name: str = Field(..., min_length=2, examples=["3 BHK"])
    carpet_area_sqft: Optional[int] = Field(default=None, gt=0)
    price_min: Optional[int] = Field(default=None, gt=0)
    price_max: Optional[int] = Field(default=None, gt=0)
    currency: str = Field(default="INR", pattern=r"^[A-Z]{3}$")
    availability_status: AvailabilityStatus = AvailabilityStatus.UNVERIFIED
    available_units_verified: Optional[int] = Field(default=None, ge=0)

    @model_validator(mode="after")
    def validate_price_bounds(self) -> "ConfigurationSpec":
        if (
            self.price_min is not None
            and self.price_max is not None
            and self.price_min > self.price_max
        ):
            raise ValueError("configuration price_min cannot exceed price_max")
        return self


class AuthorizedOffer(BaseModel):
    """Explicitly pre-approved promotional offer; agent cannot invent others."""

    offer_id: str
    title: str
    description: str
    conditions: str
    verified: bool = True
    valid_until: Optional[datetime] = None


class PropertyCreate(BaseModel):
    """Input contract for registering or updating a verified property record."""

    property_id: str = Field(..., pattern=r"^PROP-[A-Z0-9_-]+$")
    property_name: str = Field(..., min_length=2)
    city: str = Field(..., min_length=2)
    location: str = Field(..., min_length=2)
    property_type: str = Field(..., min_length=2)
    configurations: list[ConfigurationSpec] = Field(default_factory=list)
    approved_price_min: Optional[int] = Field(default=None, gt=0)
    approved_price_max: Optional[int] = Field(default=None, gt=0)
    currency: str = Field(default="INR", pattern=r"^[A-Z]{3}$")
    price_unit: str = Field(default="total_inr")
    price_verification_status: VerificationStatus = VerificationStatus.VERIFIED
    amenities: list[str] = Field(default_factory=list)
    possession_info: Optional[str] = None
    possession_verification_status: VerificationStatus = VerificationStatus.UNVERIFIED
    availability_status: AvailabilityStatus = AvailabilityStatus.UNVERIFIED
    availability_note: Optional[str] = None
    legal_registration_facts: Optional[str] = None
    legal_verification_status: VerificationStatus = VerificationStatus.UNVERIFIED
    authorized_offers: list[AuthorizedOffer] = Field(default_factory=list)
    highlights: list[str] = Field(default_factory=list)
    source_reference: str = Field(..., min_length=3)
    last_verified_at: datetime
    data_status: DataStatus = DataStatus.ACTIVE

    @model_validator(mode="after")
    def validate_prices(self) -> "PropertyCreate":
        if (
            self.approved_price_min is not None
            and self.approved_price_max is not None
            and self.approved_price_min > self.approved_price_max
        ):
            raise ValueError("approved_price_min cannot exceed approved_price_max")
        return self


class PropertyRead(PropertyCreate):
    """Property response including runtime freshness evaluation."""

    is_fresh: bool = True
    freshness_age_days: int = 0


class FitAssessmentResult(BaseModel):
    """Structured explanation of customer-to-property fit."""

    fit: FitAssessment
    reasons: list[str] = Field(default_factory=list)
    mismatches: list[str] = Field(default_factory=list)
    missing_fields: list[str] = Field(default_factory=list)
