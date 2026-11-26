"""Schema validation tests covering PRD Section 6 and Appendix A."""

import unittest
from datetime import datetime, timezone

from pydantic import ValidationError

from helpers import BACKEND_DIR  # noqa: F401 - ensures backend/src on sys.path
from bluepoint.schemas import (
    ActionResultItem,
    ActionStatus,
    ActionType,
    BudgetRange,
    CallOutcomeSchema,
    CallStatus,
    LeadCreate,
    LeadOutcome,
    PermissionStatus,
    PropertyCreate,
    PurchaseIntent,
    QualificationData,
)


class TestSchemas(unittest.TestCase):
    def test_appendix_a_call_outcome_contract(self) -> None:
        outcome = CallOutcomeSchema(
            call_id="CALL-0001",
            lead_id="LEAD-0001",
            property_id="PROP-0001",
            agent_version="v1.2",
            call_status=CallStatus.COMPLETED,
            outcome=LeadOutcome.SITE_VISIT_REQUESTED,
            qualification=QualificationData(
                budget=BudgetRange(min=6500000, max=8000000, currency="INR"),
                configuration="3 BHK",
                preferred_location="New Town",
                purchase_timeline="Within 3 months",
                intent=PurchaseIntent.HIGH,
                unknown_fields=[],
            ),
            customer_concerns=["Price comparison"],
            actions=[
                ActionResultItem(
                    type=ActionType.SITE_VISIT_REQUEST,
                    status=ActionStatus.REQUESTED,
                    reference="VISIT-REQ-0001",
                )
            ],
            do_not_call=False,
            summary="Customer is interested in a 3 BHK and requested a site visit. Request submitted.",
            human_follow_up_required=True,
        )
        self.assertEqual(outcome.actions[0].status, ActionStatus.REQUESTED)
        self.assertNotEqual(LeadOutcome.NOT_INTERESTED, LeadOutcome.DO_NOT_CALL)

    def test_invalid_phone_and_inverted_budget_rejected(self) -> None:
        with self.assertRaises(ValidationError):
            LeadCreate(
                customer_name="Bad Phone",
                phone="9830011223",  # missing + E.164
                property_id="PROP-0001",
                enquiry_source="Web",
                enquiry_timestamp=datetime.now(timezone.utc),
                contact_permission_status=PermissionStatus.GRANTED,
            )

        with self.assertRaises(ValidationError):
            BudgetRange(min=9000000, max=5000000, currency="INR")

        with self.assertRaises(ValidationError):
            PropertyCreate(
                property_id="PROP-BAD",
                property_name="Test Prop",
                city="Kolkata",
                location="New Town",
                property_type="Apartment",
                approved_price_min=9000000,
                approved_price_max=5000000,
                source_reference="Test",
                last_verified_at=datetime.now(timezone.utc),
            )


if __name__ == "__main__":
    unittest.main()
