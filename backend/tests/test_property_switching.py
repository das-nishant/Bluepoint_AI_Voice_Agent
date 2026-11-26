"""Tests for runtime property resolution, freshness, fit assessment, and multi-property prompt rendering."""

from datetime import datetime, timedelta, timezone

from helpers import IsolatedTestCase
from bluepoint.agent.prompt_renderer import render_system_prompt
from bluepoint.db.models import LeadModel, PropertyModel
from bluepoint.schemas import BudgetRange, FitAssessment, QualificationData
from bluepoint.services.agent_registry import AgentRegistryService
from bluepoint.services.property_service import PropertyService


class TestPropertySwitching(IsolatedTestCase):
    def test_never_assumes_default_property(self) -> None:
        svc = PropertyService(self.db)
        with self.assertRaises(ValueError):
            svc.get_property(None)
        with self.assertRaises(ValueError):
            svc.get_property("")
        with self.assertRaises(KeyError):
            svc.get_property("PROP-NONEXISTENT")

    def test_same_prompt_template_adapts_across_kolkata_and_bengaluru(self) -> None:
        svc = PropertyService(self.db)
        registry = AgentRegistryService(self.db)
        cfg = registry.get_version("v1.2")

        lead1 = self.db.get(LeadModel, "LEAD-0001")
        lead3 = self.db.get(LeadModel, "LEAD-0003")
        assert lead1 is not None and lead3 is not None

        prop1 = svc.get_property("PROP-0001")
        prop2 = svc.get_property("PROP-0002")

        prompt1 = render_system_prompt(cfg, lead1, prop1)
        prompt2 = render_system_prompt(cfg, lead3, prop2)

        self.assertIn("Bluepoint Serenity", prompt1)
        self.assertIn("Kolkata", prompt1)
        self.assertNotIn("Bluepoint Horizon", prompt1)

        self.assertIn("Bluepoint Horizon", prompt2)
        self.assertIn("Bengaluru", prompt2)
        self.assertNotIn("Bluepoint Serenity", prompt2)

    def test_stale_property_detected_and_downgrades_fit(self) -> None:
        prop_row = self.db.get(PropertyModel, "PROP-0001")
        assert prop_row is not None
        prop_row.last_verified_at = datetime.now(timezone.utc) - timedelta(days=90)
        self.db.commit()

        svc = PropertyService(self.db)
        prop = svc.get_property("PROP-0001")
        self.assertFalse(prop.is_fresh)

        fit = svc.assess_fit(
            prop,
            QualificationData(
                budget=BudgetRange(min=6500000, max=8000000, currency="INR"),
                configuration="3 BHK",
                preferred_location="New Town",
                purchase_timeline="Within 3 months",
            ),
        )
        self.assertEqual(fit.fit, FitAssessment.POTENTIALLY_SUITABLE)
