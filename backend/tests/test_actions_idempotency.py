"""Tests for idempotent actions, REQUESTED vs CONFIRMED separation, and action failures."""

from helpers import IsolatedTestCase
from bluepoint.db.models import ActionAuditModel, LeadModel
from bluepoint.schemas import ActionStatus, LeadOutcome, SiteVisitRequest
from bluepoint.services.action_service import ActionService


class TestActionsIdempotency(IsolatedTestCase):
    def test_site_visit_is_requested_never_confirmed_and_is_idempotent(self) -> None:
        svc = ActionService(self.db)
        req = SiteVisitRequest(
            lead_id="LEAD-0001",
            property_id="PROP-0001",
            preferred_date="Saturday",
            preferred_slot="11:00 AM",
            customer_confirmed=True,
            idempotency_key="idem-visit-100",
        )
        first = svc.create_site_visit_request(req)
        second = svc.create_site_visit_request(req)

        self.assertEqual(first.status, ActionStatus.REQUESTED)
        self.assertFalse(first.idempotent_replay)
        self.assertTrue(second.idempotent_replay)
        self.assertEqual(first.reference, second.reference)
        self.assertEqual(
            self.db.query(ActionAuditModel).filter(ActionAuditModel.idempotency_key == "idem-visit-100").count(),
            1,
        )

    def test_action_failure_returns_failed_and_does_not_mark_visit_requested(self) -> None:
        resp = self.client.post(
            "/api/v1/actions/site-visits",
            json={
                "lead_id": "LEAD-0002",
                "property_id": "PROP-0001",
                "preferred_date": "Sunday",
                "customer_confirmed": True,
                "idempotency_key": "idem-fail-200",
                "simulate_failure": True,
            },
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertEqual(body["status"], "FAILED")
        self.assertIsNone(body["reference"])
        self.assertIn("Do NOT tell the customer", body["spoken_guidance"])

        lead = self.db.get(LeadModel, "LEAD-0002")
        assert lead is not None
        self.assertNotEqual(lead.lead_status, LeadOutcome.SITE_VISIT_REQUESTED.value)

    def test_unconfirmed_customer_site_visit_rejected_safely(self) -> None:
        svc = ActionService(self.db)
        res = svc.create_site_visit_request(
            SiteVisitRequest(
                lead_id="LEAD-0001",
                property_id="PROP-0001",
                customer_confirmed=False,
                idempotency_key="idem-unconfirmed-300",
            )
        )
        self.assertEqual(res.status, ActionStatus.FAILED)
