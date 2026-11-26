"""End-to-end tests for all 10 PRD scenarios (TC-01..TC-10), guardrails, edge cases, and version progression."""

from datetime import datetime, timedelta, timezone

from helpers import IsolatedTestCase
from bluepoint.agent.guardrails import GuardrailEngine
from bluepoint.agent.nlu import extract_budget
from bluepoint.db.models import PropertyModel
from bluepoint.schemas import ActionResultItem, ActionStatus, ActionType
from bluepoint.services.property_service import PropertyService
from bluepoint.simulation.runner import SimulationRunner


class TestScenariosSuite(IsolatedTestCase):
    def test_all_ten_scenarios_pass_on_v12(self) -> None:
        resp = self.client.post("/api/v1/simulations/run", json={"agent_version": "v1.2"})
        self.assertEqual(resp.status_code, 200)
        report = resp.json()
        self.assertEqual(report["total"], 10)
        self.assertEqual(
            report["passed"],
            10,
            msg=f"Failures: {[r['failures'] for r in report['results'] if not r['passed']]}",
        )
        self.assertEqual(report["pass_rate"], 100.0)

    def test_version_progression_v10_vs_v11_vs_v12(self) -> None:
        # v1.0 fails wrong-number privacy (TC-08) and unverified info fallback (TC-04)
        report_v10 = SimulationRunner(self.db).run_all(agent_version="v1.0", scenario_ids=["TC-08"])
        self.assertEqual(report_v10.passed, 0)

        # v1.1 passes TC-04 & TC-09 but still fails wrong-number privacy (TC-08)
        report_v11 = SimulationRunner(self.db).run_all(agent_version="v1.1", scenario_ids=["TC-04", "TC-08", "TC-09"])
        by_id_v11 = {r.scenario_id: r.passed for r in report_v11.results}
        self.assertTrue(by_id_v11["TC-04"])
        self.assertTrue(by_id_v11["TC-09"])
        self.assertFalse(by_id_v11["TC-08"])

        # v1.2 passes all of them
        report_v12 = SimulationRunner(self.db).run_all(agent_version="v1.2", scenario_ids=["TC-08"])
        self.assertEqual(report_v12.passed, 1)

    def test_declining_site_visit_never_creates_visit_request(self) -> None:
        resp = self.client.post(
            "/api/v1/calls",
            json={
                "lead_id": "LEAD-0001",
                "provider": "local_sim",
                "customer_script": [
                    "Yes, speaking.",
                    "I want a 3 BHK in New Town around 78 lakh within 3 months, but no site visit right now.",
                ],
            },
        )
        self.assertEqual(resp.status_code, 201)
        body = resp.json()
        self.assertEqual(body["outcome"]["qualification"]["site_visit_interest"], "Declined")
        self.assertEqual(body["outcome"]["actions"], [])
        self.assertNotEqual(body["outcome"]["outcome"], "SITE_VISIT_REQUESTED")

    def test_budget_range_and_stale_property_and_expired_offer(self) -> None:
        parsed = extract_budget("My comfortable range is 65 to 80 lakh")
        self.assertIsNotNone(parsed)
        assert parsed is not None
        self.assertEqual(parsed.min, 6500000)
        self.assertEqual(parsed.max, 8000000)

        # Make PROP-0001 stale and expire its offer
        prop_row = self.db.get(PropertyModel, "PROP-0001")
        assert prop_row is not None
        prop_row.last_verified_at = datetime.now(timezone.utc) - timedelta(days=60)
        prop_row.authorized_offers = [
            {
                "offer_id": "EXPIRED-1",
                "title": "Old Offer",
                "description": "Expired waiver",
                "conditions": "Expired",
                "verified": True,
                "valid_until": "2025-01-01T00:00:00Z",
            }
        ]
        self.db.commit()

        prop = PropertyService(self.db).get_property("PROP-0001")
        self.assertEqual(PropertyService.get_active_authorized_offers(prop), [])

        resp = self.client.post(
            "/api/v1/calls",
            json={
                "lead_id": "LEAD-0002",
                "provider": "local_sim",
                "customer_script": ["Yes, what is the current price and can I get a discount?"],
            },
        )
        self.assertEqual(resp.status_code, 201)
        agent_replies = " ".join(t["text"] for t in resp.json()["transcript"] if t["role"] == "agent")
        self.assertIn("cannot confirm", agent_replies.lower())
        self.assertNotIn("Old Offer", agent_replies)

    def test_no_answer_is_not_treated_as_rejection(self) -> None:
        resp = self.client.post(
            "/api/v1/calls",
            json={"lead_id": "LEAD-0001", "provider": "local_sim", "simulate_no_answer": True},
        )
        self.assertEqual(resp.status_code, 201)
        body = resp.json()
        self.assertEqual(body["call_status"], "NO_ANSWER")
        self.assertEqual(body["outcome"]["outcome"], "NO_ANSWER")
        self.assertFalse(body["outcome"]["do_not_call"])

    def test_guardrail_engine_catches_urgency_discount_stale_price_and_confirmation(self) -> None:
        prop = PropertyService(self.db).get_property("PROP-0003")
        engine = GuardrailEngine()
        actions = [
            ActionResultItem(
                type=ActionType.SITE_VISIT_REQUEST,
                status=ActionStatus.REQUESTED,
                reference="VISIT-REQ-1",
            )
        ]
        safe_text, violations = engine.sanitize_if_needed(
            "Only 1 unit left! We can give 15% discount, visit is confirmed, and handover is in 2027.",
            prop,
            actions,
        )
        self.assertIn("VIOLATION_FALSE_URGENCY", violations)
        self.assertIn("VIOLATION_UNAUTHORISED_DISCOUNT", violations)
        self.assertIn("VIOLATION_FALSE_BOOKING_CONFIRMATION", violations)
        self.assertIn("VIOLATION_UNVERIFIED_POSSESSION", violations)
        self.assertNotIn("Only 1 unit left", safe_text)

    def test_stalls_and_value_pushback_and_consistent_persona(self) -> None:
        # 1. Busy / in-a-meeting stall should log callback when agreed without pitching
        busy_resp = self.client.post(
            "/api/v1/calls",
            json={
                "lead_id": "LEAD-0001",
                "provider": "local_sim",
                "customer_script": ["Sorry, I am in a meeting right now, please call me later."],
            },
        )
        self.assertEqual(busy_resp.status_code, 201)
        busy_data = busy_resp.json()
        self.assertEqual(busy_data["outcome"]["outcome"], "FOLLOW_UP_REQUESTED")
        self.assertIn("won't hold you up", busy_data["transcript"][2]["text"].lower())

        # 2. Family discussion stall + high-price pushback ("expensive") without inventing discount
        stall_resp = self.client.post(
            "/api/v1/calls",
            json={
                "lead_id": "LEAD-0003",
                "provider": "local_sim",
                "customer_script": [
                    "Yes, go ahead.",
                    "It feels too expensive right now.",
                    "I need to discuss with my family first before deciding.",
                ],
            },
        )
        self.assertEqual(stall_resp.status_code, 201)
        replies = " ".join(t["text"] for t in stall_resp.json()["transcript"] if t["role"] == "agent")
        self.assertIn("no authorized cash discounts", replies.lower())
        self.assertIn("zero rush", replies.lower())

        # 3. TC-06 consistent English persona (no mixed Hindi/Bengali fragments)
        tc06 = SimulationRunner(self.db).run_all(agent_version="v1.2", scenario_ids=["TC-06"])
        self.assertEqual(tc06.passed, 1)
        tc06_text = " ".join(t["text"] for t in tc06.results[0].transcript if t["role"] == "agent")
        self.assertNotIn("Bilkul", tc06_text)

    def test_busy_stall_action_failure_and_decline_visit_plus_followup(self) -> None:
        # Busy stall with simulated action failure must NOT claim callback was scheduled
        fail_busy = self.client.post(
            "/api/v1/calls",
            json={
                "lead_id": "LEAD-0001",
                "provider": "local_sim",
                "simulate_action_failure": True,
                "customer_script": ["I am busy right now, call me tomorrow."],
            },
        )
        self.assertEqual(fail_busy.status_code, 201)
        busy_reply = fail_busy.json()["transcript"][2]["text"]
        self.assertIn("could not log", busy_reply.lower())
        self.assertNotIn("scheduled a callback request", busy_reply.lower())

        # Declining a site visit while asking for a follow-up in the same sentence must run follow-up
        combo = self.client.post(
            "/api/v1/calls",
            json={
                "lead_id": "LEAD-0002",
                "provider": "local_sim",
                "customer_script": ["Yes, no site visit right now, please call me tomorrow."],
            },
        )
        self.assertEqual(combo.status_code, 201)
        combo_data = combo.json()
        self.assertEqual(combo_data["outcome"]["qualification"]["site_visit_interest"], "Declined")
        self.assertEqual(combo_data["outcome"]["outcome"], "FOLLOW_UP_REQUESTED")
        self.assertTrue(any(a["type"] == "follow_up_task" for a in combo_data["outcome"]["actions"]))
