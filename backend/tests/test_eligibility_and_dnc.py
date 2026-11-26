"""Tests for pre-call eligibility gate, DNC, permission checks, and phone-level suppression."""

from datetime import datetime, timezone
from unittest.mock import patch

from helpers import IsolatedTestCase
from bluepoint.config import get_settings
from bluepoint.db.models import CallModel, ConsentAuditModel, LeadModel, PropertyModel
from bluepoint.schemas import (
    CallOutcomeSchema,
    CallStatus,
    DoNotCallRequest,
    LeadOutcome,
    PurchaseIntent,
    QualificationData,
)
from bluepoint.services.action_service import ActionService
from bluepoint.services.call_service import CallService
from bluepoint.services.eligibility import EligibilityService


class TestEligibilityAndDNC(IsolatedTestCase):
    def test_eligible_lead_passes_and_writes_consent_audit(self) -> None:
        elig = EligibilityService(self.db).check_call_eligibility("LEAD-0001")
        self.assertTrue(elig.eligible)
        self.assertEqual(elig.reasons, [])
        audit = self.db.get(ConsentAuditModel, elig.audit_event_id)
        self.assertIsNotNone(audit)
        self.assertTrue(audit.allowed)
        self.assertEqual(audit.status, "ALLOWED")

    def test_denied_permission_and_dnc_leads_are_blocked_by_api(self) -> None:
        # LEAD-0005 has contact_permission_status=DENIED
        resp_denied = self.client.post("/api/v1/calls", json={"lead_id": "LEAD-0005"})
        self.assertEqual(resp_denied.status_code, 403)
        self.assertIn("GRANTED", str(resp_denied.json()))

        # LEAD-0006 has do_not_call=True
        resp_dnc = self.client.post("/api/v1/calls", json={"lead_id": "LEAD-0006"})
        self.assertEqual(resp_dnc.status_code, 403)
        self.assertIn("do_not_call=True", str(resp_dnc.json()))

    def test_phone_suppression_blocks_new_duplicate_lead(self) -> None:
        # Suppress LEAD-0002's phone
        ActionService(self.db).record_do_not_call(
            DoNotCallRequest(lead_id="LEAD-0002", reason="opt_out", idempotency_key="dnc-test-1")
        )
        lead2 = self.db.get(LeadModel, "LEAD-0002")
        assert lead2 is not None

        # Create a brand new lead using the same phone with GRANTED permission
        new_lead = LeadModel(
            lead_id="LEAD-DUP-999",
            customer_name="Duplicate Phone Buyer",
            phone=lead2.phone,
            property_id="PROP-0002",
            enquiry_source="Portal",
            enquiry_timestamp=datetime.now(timezone.utc),
            contact_permission_status="GRANTED",
            permission_source="Portal checkbox",
            permission_timestamp=datetime.now(timezone.utc),
            do_not_call=False,
        )
        self.db.add(new_lead)
        self.db.commit()

        elig = EligibilityService(self.db).check_call_eligibility("LEAD-DUP-999")
        self.assertFalse(elig.eligible)
        self.assertTrue(any("suppression list" in r for r in elig.reasons))

    def test_archived_property_blocks_calling(self) -> None:
        prop = self.db.get(PropertyModel, "PROP-0003")
        assert prop is not None
        prop.data_status = "ARCHIVED"
        self.db.commit()

        elig = EligibilityService(self.db).check_call_eligibility("LEAD-0004")
        self.assertFalse(elig.eligible)
        self.assertTrue(any("ARCHIVED" in r for r in elig.reasons))

    def test_calling_hours_timezone_gate_and_direct_outcome_dnc_suppression(self) -> None:
        settings = get_settings()
        with patch.object(settings, "enforce_calling_hours", True):
            # 18:00 UTC = 23:30 IST (outside 9-20 Asia/Kolkata)
            late_utc = datetime(2026, 11, 26, 18, 0, tzinfo=timezone.utc)
            blocked = EligibilityService(self.db).check_call_eligibility("LEAD-0001", now=late_utc)
            self.assertFalse(blocked.eligible)
            self.assertTrue(any("Asia/Kolkata" in r for r in blocked.reasons))

            # 05:00 UTC = 10:30 IST (inside 9-20 Asia/Kolkata)
            morning_utc = datetime(2026, 11, 26, 5, 0, tzinfo=timezone.utc)
            allowed = EligibilityService(self.db).check_call_eligibility("LEAD-0001", now=morning_utc)
            self.assertTrue(allowed.eligible)

        # Direct CallService.save_outcome with do_not_call=True must record phone suppression
        self.db.add(
            CallModel(
                call_id="CALL-OUT-DNC",
                lead_id="LEAD-0003",
                property_id="PROP-0002",
                provider="local_sim",
                agent_version="v1.2",
                correlation_id="CORR-DNC",
                call_status=CallStatus.COMPLETED.value,
            )
        )
        self.db.commit()
        CallService(self.db).save_outcome(
            CallOutcomeSchema(
                call_id="CALL-OUT-DNC",
                lead_id="LEAD-0003",
                property_id="PROP-0002",
                agent_version="v1.2",
                call_status=CallStatus.TERMINATED_OPT_OUT,
                outcome=LeadOutcome.DO_NOT_CALL,
                qualification=QualificationData(intent=PurchaseIntent.NONE),
                do_not_call=True,
                summary="Customer opted out directly via outcome endpoint.",
            )
        )
        lead3 = self.db.get(LeadModel, "LEAD-0003")
        assert lead3 is not None
        self.assertTrue(EligibilityService(self.db).is_phone_suppressed(lead3.phone))
