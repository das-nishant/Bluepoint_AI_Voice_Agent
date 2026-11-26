"""Hard pre-call eligibility, permission, and suppression gate (FR-02, FR-19)."""

import re
import uuid
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import select
from sqlalchemy.orm import Session

from bluepoint.config import get_settings
from bluepoint.db.models import (
    ConsentAuditModel,
    LeadModel,
    PropertyModel,
    SuppressionEntryModel,
)
from bluepoint.schemas import DataStatus, EligibilityResult, PermissionStatus

E164_RE = re.compile(r"^\+[1-9]\d{6,14}$")


class EligibilityService:
    """Enforces consent, DNC, suppression list, and property readiness prior to dialing."""

    def __init__(self, db: Session):
        self.db = db

    @staticmethod
    def _ensure_utc(dt: datetime | None) -> datetime | None:
        if dt is None:
            return None
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt

    def is_phone_suppressed(self, phone: str) -> bool:
        """Return True if a phone number has an active suppression entry."""
        stmt = select(SuppressionEntryModel).where(
            SuppressionEntryModel.phone == phone,
            SuppressionEntryModel.active.is_(True),
        )
        return self.db.execute(stmt).first() is not None

    def check_call_eligibility(
        self,
        lead_id: str,
        now: datetime | None = None,
    ) -> EligibilityResult:
        """Validate all calling rules and persist an auditable ConsentAudit entry."""
        settings = get_settings()
        checked_at = now or datetime.now(timezone.utc)
        reasons: list[str] = []

        lead = self.db.get(LeadModel, lead_id)
        if lead is None:
            reasons.append(f"Lead '{lead_id}' not found.")
            event_id = self._record_audit(
                lead_id=lead_id,
                event_type="ELIGIBILITY_CHECK",
                allowed=False,
                reason="; ".join(reasons),
                permission_source=None,
                status="BLOCKED_NOT_FOUND",
                created_at=checked_at,
            )
            return EligibilityResult(
                eligible=False,
                lead_id=lead_id,
                property_id="UNKNOWN",
                reasons=reasons,
                checked_at=checked_at,
                audit_event_id=event_id,
            )

        if lead.do_not_call:
            reasons.append("Lead has do_not_call=True.")

        if lead.wrong_number_flagged:
            reasons.append("Lead is flagged as wrong_number.")

        if self.is_phone_suppressed(lead.phone):
            reasons.append("Phone number is on the active suppression list.")

        if lead.contact_permission_status != PermissionStatus.GRANTED.value:
            reasons.append(
                f"Contact permission is '{lead.contact_permission_status}', required 'GRANTED'."
            )

        if not lead.permission_source or lead.permission_timestamp is None:
            reasons.append("Documented permission_source and permission_timestamp are required.")

        if not E164_RE.match(lead.phone):
            reasons.append(f"Phone '{lead.phone}' is not valid E.164 format.")

        prop = self.db.get(PropertyModel, lead.property_id)
        if prop is None:
            reasons.append(f"Associated property '{lead.property_id}' does not exist.")
        elif prop.data_status == DataStatus.ARCHIVED.value:
            reasons.append(f"Property '{lead.property_id}' is ARCHIVED.")

        if settings.enforce_calling_hours:
            try:
                tz = ZoneInfo(settings.calling_timezone)
            except ZoneInfoNotFoundError:
                tz = timezone.utc
            local_hour = self._ensure_utc(checked_at).astimezone(tz).hour  # type: ignore[union-attr]
            if not (settings.calling_hour_start <= local_hour < settings.calling_hour_end):
                reasons.append(
                    f"Current hour ({local_hour} {settings.calling_timezone}) is outside configured calling window "
                    f"[{settings.calling_hour_start}, {settings.calling_hour_end})."
                )

        eligible = len(reasons) == 0
        reason_text = "All eligibility, consent, and suppression checks passed." if eligible else "; ".join(reasons)
        status = "ALLOWED" if eligible else "BLOCKED"

        event_id = self._record_audit(
            lead_id=lead.lead_id,
            event_type="ELIGIBILITY_CHECK",
            allowed=eligible,
            reason=reason_text,
            permission_source=lead.permission_source,
            status=status,
            created_at=checked_at,
        )

        return EligibilityResult(
            eligible=eligible,
            lead_id=lead.lead_id,
            property_id=lead.property_id,
            reasons=reasons,
            checked_at=checked_at,
            audit_event_id=event_id,
        )

    def _record_audit(
        self,
        *,
        lead_id: str,
        event_type: str,
        allowed: bool,
        reason: str,
        permission_source: str | None,
        status: str,
        created_at: datetime,
    ) -> str:
        event_id = f"CONSENT-{uuid.uuid4().hex[:12].upper()}"
        audit = ConsentAuditModel(
            event_id=event_id,
            lead_id=lead_id,
            call_id=None,
            event_type=event_type,
            allowed=allowed,
            reason=reason,
            permission_source=permission_source,
            permission_version="v1.0",
            channel="voice",
            purpose="property_enquiry_followup",
            status=status,
            created_at=created_at,
        )
        self.db.add(audit)
        self.db.commit()
        return event_id
