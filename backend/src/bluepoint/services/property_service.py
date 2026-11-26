"""Property resolution, freshness evaluation, and buyer fit assessment (FR-03, FR-09)."""

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from bluepoint.config import get_settings
from bluepoint.db.models import PropertyModel
from bluepoint.schemas import (
    AuthorizedOffer,
    AvailabilityStatus,
    ConfigurationSpec,
    DataStatus,
    FitAssessment,
    FitAssessmentResult,
    PropertyCreate,
    PropertyRead,
    QualificationData,
    VerificationStatus,
)


def format_inr(amount: int | None) -> str:
    """Format INR integers into readable Indian Lakh/Crore strings."""
    if amount is None:
        return "Unverified"
    if amount >= 10_000_000:
        return f"INR {amount / 10_000_000:.2f} Cr"
    if amount >= 100_000:
        return f"INR {amount / 100_000:.1f} lakh"
    return f"INR {amount:,}"


class PropertyService:
    """Resolves verified property data strictly by property_id without defaulting."""

    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def _ensure_utc(dt: datetime) -> datetime:
        return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)

    @classmethod
    def get_active_authorized_offers(
        cls,
        prop: PropertyRead,
        now: datetime | None = None,
    ) -> list[AuthorizedOffer]:
        """Return only verified, non-expired authorized promotional offers."""
        current = now or datetime.now(timezone.utc)
        return [
            offer
            for offer in prop.authorized_offers
            if offer.verified and (offer.valid_until is None or cls._ensure_utc(offer.valid_until) >= current)
        ]

    def to_read_model(self, prop: PropertyModel, now: datetime | None = None) -> PropertyRead:
        settings = get_settings()
        current = now or datetime.now(timezone.utc)
        verified_at = self._ensure_utc(prop.last_verified_at)
        age_days = max(0, (current - verified_at).days)
        is_fresh = (
            prop.data_status == DataStatus.ACTIVE.value
            and age_days <= settings.property_freshness_max_days
        )
        return PropertyRead(
            property_id=prop.property_id,
            property_name=prop.property_name,
            city=prop.city,
            location=prop.location,
            property_type=prop.property_type,
            configurations=[ConfigurationSpec.model_validate(c) for c in (prop.configurations or [])],
            approved_price_min=prop.approved_price_min,
            approved_price_max=prop.approved_price_max,
            currency=prop.currency,
            price_unit=prop.price_unit,
            price_verification_status=VerificationStatus(prop.price_verification_status),
            amenities=list(prop.amenities or []),
            possession_info=prop.possession_info,
            possession_verification_status=VerificationStatus(prop.possession_verification_status),
            availability_status=AvailabilityStatus(prop.availability_status),
            availability_note=prop.availability_note,
            legal_registration_facts=prop.legal_registration_facts,
            legal_verification_status=VerificationStatus(prop.legal_verification_status),
            authorized_offers=[AuthorizedOffer.model_validate(o) for o in (prop.authorized_offers or [])],
            highlights=list(prop.highlights or []),
            source_reference=prop.source_reference,
            last_verified_at=verified_at,
            data_status=DataStatus(prop.data_status),
            is_fresh=is_fresh,
            freshness_age_days=age_days,
        )

    def list_properties(self) -> list[PropertyRead]:
        stmt = select(PropertyModel).order_by(PropertyModel.property_id)
        return [self.to_read_model(p) for p in self.db.scalars(stmt).all()]

    def get_property(self, property_id: str | None) -> PropertyRead:
        """Resolve property strictly by ID; never fall back to a default property."""
        if not property_id:
            raise ValueError("property_id is required; a default property cannot be assumed.")
        prop = self.db.get(PropertyModel, property_id)
        if prop is None:
            raise KeyError(f"Property '{property_id}' not found.")
        return self.to_read_model(prop)

    def upsert_property(self, payload: PropertyCreate) -> PropertyRead:
        existing = self.db.get(PropertyModel, payload.property_id)
        data = payload.model_dump(mode="json")
        # Restore datetime instance for SQLAlchemy DateTime column
        data["last_verified_at"] = payload.last_verified_at
        if existing is None:
            model = PropertyModel(**data)
            self.db.add(model)
        else:
            for key, value in data.items():
                setattr(existing, key, value)
            model = existing
        self.db.commit()
        self.db.refresh(model)
        return self.to_read_model(model)

    def assess_fit(
        self,
        prop: PropertyRead,
        qualification: QualificationData,
    ) -> FitAssessmentResult:
        """Compare buyer qualification against verified property bounds."""
        reasons: list[str] = []
        mismatches: list[str] = []
        missing_fields: list[str] = []

        # 1. Configuration fit
        requested_config = (qualification.configuration or "").strip().lower()
        matching_config: ConfigurationSpec | None = None
        if requested_config:
            for cfg in prop.configurations:
                if cfg.name.lower() == requested_config:
                    matching_config = cfg
                    break
            if matching_config is None:
                available_names = ", ".join(c.name for c in prop.configurations) or "none listed"
                mismatches.append(
                    f"Requested configuration '{qualification.configuration}' is not offered at "
                    f"{prop.property_name} (available: {available_names})."
                )
            else:
                reasons.append(f"Configuration '{matching_config.name}' matches {prop.property_name}.")
        else:
            missing_fields.append("configuration")

        # 2. Budget fit
        price_floor = matching_config.price_min if matching_config and matching_config.price_min else prop.approved_price_min
        price_ceil = matching_config.price_max if matching_config and matching_config.price_max else prop.approved_price_max
        if qualification.budget and (qualification.budget.max is not None or qualification.budget.min is not None):
            buyer_max = qualification.budget.max if qualification.budget.max is not None else qualification.budget.min
            if price_floor is not None and buyer_max is not None:
                if buyer_max < price_floor:
                    mismatches.append(
                        f"Buyer max budget ({format_inr(buyer_max)}) is below verified starting price "
                        f"({format_inr(price_floor)}) for {prop.property_name}."
                    )
                else:
                    reasons.append(
                        f"Budget ({format_inr(buyer_max)}) aligns with verified range starting at {format_inr(price_floor)}."
                    )
            else:
                missing_fields.append("verified_property_price")
        else:
            missing_fields.append("budget")

        # 3. Location fit
        pref_loc = (qualification.preferred_location or "").strip().lower()
        if pref_loc:
            prop_loc_tokens = f"{prop.city} {prop.location}".lower()
            loc_parts = [p.strip() for p in pref_loc.replace(",", " ").split() if len(p.strip()) >= 3]
            if any(tok in prop_loc_tokens for tok in loc_parts):
                reasons.append(f"Preferred location '{qualification.preferred_location}' aligns with {prop.location}, {prop.city}.")
            else:
                mismatches.append(
                    f"Preferred location '{qualification.preferred_location}' differs from {prop.location}, {prop.city}."
                )
        else:
            missing_fields.append("preferred_location")

        if not qualification.purchase_timeline:
            missing_fields.append("purchase_timeline")

        if mismatches:
            return FitAssessmentResult(
                fit=FitAssessment.UNSUITABLE,
                reasons=reasons,
                mismatches=mismatches,
                missing_fields=missing_fields,
            )

        if not prop.is_fresh:
            return FitAssessmentResult(
                fit=FitAssessment.POTENTIALLY_SUITABLE,
                reasons=reasons + ["Property data freshness exceeded threshold; live re-verification advised."],
                mismatches=mismatches,
                missing_fields=missing_fields,
            )

        if reasons and not missing_fields:
            return FitAssessmentResult(
                fit=FitAssessment.SUITABLE,
                reasons=reasons,
                mismatches=[],
                missing_fields=[],
            )

        if reasons:
            return FitAssessmentResult(
                fit=FitAssessment.POTENTIALLY_SUITABLE,
                reasons=reasons,
                mismatches=[],
                missing_fields=missing_fields,
            )

        return FitAssessmentResult(
            fit=FitAssessment.UNKNOWN,
            reasons=[],
            mismatches=[],
            missing_fields=missing_fields,
        )
