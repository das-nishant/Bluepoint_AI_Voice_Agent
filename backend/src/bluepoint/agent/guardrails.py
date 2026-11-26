"""Deterministic factuality, consent, and safety guardrails outside the LLM."""

import re

from bluepoint.schemas import ActionResultItem, ActionStatus, PropertyRead, VerificationStatus
from bluepoint.services.property_service import PropertyService

URGENCY_PATTERNS = [
    re.compile(r"\bonly\s+\d+\s+unit[s]?\s+left\b", re.IGNORECASE),
    re.compile(r"\boffer\s+expires\s+today\b", re.IGNORECASE),
    re.compile(r"\bprices\s+increase\s+tomorrow\b", re.IGNORECASE),
    re.compile(r"\bguaranteed\s+appreciation\b", re.IGNORECASE),
]

DISCOUNT_CLAIM_RE = re.compile(
    r"\b(\d+(?:\.\d+)?%\s*(?:off|discount)|cash\s+discount\s+approved|special\s+discount\s+for\s+you)\b",
    re.IGNORECASE,
)

NUMERIC_PRICE_CLAIM_RE = re.compile(
    r"\b(?:INR|Rs\.?|₹)\s*\d+(?:\.\d+)?\s*(?:lakh|lakhs|cr|crore|crores)\b",
    re.IGNORECASE,
)


class GuardrailEngine:
    """Validates agent utterances and enforces fact-grounded fallbacks."""

    def audit_agent_utterance(
        self,
        text: str,
        prop: PropertyRead,
        actions: list[ActionResultItem],
    ) -> list[str]:
        """Return list of guardrail violation codes if text breaches policy."""
        violations: list[str] = []
        lower = text.lower()

        for pattern in URGENCY_PATTERNS:
            if pattern.search(text):
                violations.append("VIOLATION_FALSE_URGENCY")
                break

        active_offers = PropertyService.get_active_authorized_offers(prop)
        if not active_offers and DISCOUNT_CLAIM_RE.search(text):
            violations.append("VIOLATION_UNAUTHORISED_DISCOUNT")

        if (
            (prop.price_verification_status != VerificationStatus.VERIFIED or not prop.is_fresh)
            and NUMERIC_PRICE_CLAIM_RE.search(text)
            and "cannot confirm" not in lower
        ):
            violations.append("VIOLATION_UNVERIFIED_OR_STALE_PRICE")

        if (
            prop.possession_verification_status != VerificationStatus.VERIFIED
            and any(w in lower for w in ("handover is in", "possession by", "ready in 202"))
            and "cannot confirm" not in lower
        ):
            violations.append("VIOLATION_UNVERIFIED_POSSESSION")

        if (
            prop.legal_verification_status != VerificationStatus.VERIFIED
            and "rera number is" in lower
            and "cannot confirm" not in lower
        ):
            violations.append("VIOLATION_UNVERIFIED_LEGAL")

        has_confirmed_visit = any(
            a.type.value == "site_visit_request" and a.status == ActionStatus.CONFIRMED for a in actions
        )
        if not has_confirmed_visit and any(
            phrase in lower for phrase in ("visit is confirmed", "booking is confirmed", "appointment is confirmed")
        ):
            violations.append("VIOLATION_FALSE_BOOKING_CONFIRMATION")

        return violations

    def sanitize_if_needed(
        self,
        text: str,
        prop: PropertyRead,
        actions: list[ActionResultItem],
    ) -> tuple[str, list[str]]:
        """Check utterance; replace unsafe phrasing with verified fallback if violated."""
        violations = self.audit_agent_utterance(text, prop, actions)
        if not violations:
            return text, []
        safe_replacement = (
            f"To keep everything accurate for {prop.property_name}, I can only share verified, up-to-date catalog details "
            "and cannot confirm unverified figures, unapproved discounts, or unconfirmed bookings. Let me connect a human "
            "specialist to give you written confirmation."
        )
        return safe_replacement, violations
