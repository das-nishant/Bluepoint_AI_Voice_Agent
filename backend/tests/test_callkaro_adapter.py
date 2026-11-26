"""Tests for CallKaro AI adapter outbound payload, missing credentials guard, webhooks, and mid-call tools."""

from unittest.mock import patch

import httpx

from helpers import IsolatedTestCase
from bluepoint.adapters.callkaro import CallKaroAdapter, CallKaroConfigurationError
from bluepoint.config import get_settings
from bluepoint.db.models import CallModel, LeadModel
from bluepoint.schemas import CallStatus, LeadOutcome
from bluepoint.services.eligibility import EligibilityService
from bluepoint.services.property_service import PropertyService


class TestCallKaroAdapter(IsolatedTestCase):
    def test_outbound_payload_contains_verified_runtime_metadata(self) -> None:
        lead = self.db.get(LeadModel, "LEAD-0003")
        assert lead is not None
        prop = PropertyService(self.db).get_property(lead.property_id)

        adapter = CallKaroAdapter(self.db)
        payload = adapter.build_outbound_payload(
            call_id="CALL-CK-01",
            correlation_id="CORR-CK-01",
            lead=lead,
            prop=prop,
            agent_id="ck_agent_bluepoint_v12",
        )
        self.assertEqual(payload["to_number"], lead.phone)
        self.assertEqual(payload["agent_id"], "ck_agent_bluepoint_v12")
        self.assertEqual(payload["metadata"]["property_id"], "PROP-0002")
        self.assertEqual(payload["metadata"]["property_name"], "Bluepoint Horizon")
        self.assertEqual(payload["metadata"]["call_id"], "CALL-CK-01")

    def test_missing_callkaro_credentials_returns_503_without_faking_call(self) -> None:
        resp = self.client.post(
            "/api/v1/calls",
            json={"lead_id": "LEAD-0001", "provider": "callkaro"},
        )
        self.assertEqual(resp.status_code, 503)
        self.assertIn("CALLKARO_API_KEY", resp.json()["detail"])

    def test_call_ended_webhook_maps_transcript_qualification_and_opt_out(self) -> None:
        self.db.add(
            CallModel(
                call_id="CALL-WH-99",
                lead_id="LEAD-0002",
                property_id="PROP-0001",
                provider="callkaro",
                provider_call_id="ck_sid_999",
                agent_version="v1.2",
                correlation_id="CORR-WH-99",
                call_status=CallStatus.INITIATED.value,
            )
        )
        self.db.commit()

        webhook_payload = {
            "event": "call_ended",
            "data": {
                "callSid": "ck_sid_999",
                "versionId": "v1.2",
                "recordingUrl": "https://callkaro.ai/recordings/ck_sid_999.mp3",
                "call_duration": 94,
                "hangup_reason": "CLIENT_INITIATED",
                "call_metadata": {"call_id": "CALL-WH-99"},
                "transcript": [
                    {"role": "agent", "text": "Hello Rohan, this is Bluepoint AI..."},
                    {"role": "user", "text": "Stop calling me please."},
                ],
                "post_call": {
                    "preferred_configuration": "2 BHK",
                    "preferred_location": "Kolkata",
                    "purchase_intent": "NONE",
                    "outcome": "DO_NOT_CALL",
                    "human_follow_up_required": "false",
                },
                "functions_called": [
                    {"name": "record_do_not_call", "success": True, "reference": "DNC-CK-1"}
                ],
                "disposition_reason": "Customer requested Do Not Call suppression.",
            },
        }
        resp = self.client.post("/api/v1/webhooks/callkaro", json=webhook_payload)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json()["outcome"], LeadOutcome.DO_NOT_CALL.value)

        # Verify durable suppression took effect
        self.assertFalse(EligibilityService(self.db).check_call_eligibility("LEAD-0002").eligible)

    def test_midcall_tool_endpoints_for_callkaro(self) -> None:
        resp_lookup = self.client.post(
            "/api/v1/tools/callkaro/lookup_property_facts",
            json={"property_id": "PROP-0002"},
        )
        self.assertEqual(resp_lookup.status_code, 200)
        self.assertEqual(resp_lookup.json()["property"]["city"], "Bengaluru")

        resp_visit = self.client.post(
            "/api/v1/tools/callkaro/request_site_visit",
            json={
                "lead_id": "LEAD-0003",
                "property_id": "PROP-0002",
                "preferred_date": "Saturday",
                "idempotency_key": "ck-midcall-visit-1",
            },
        )
        self.assertEqual(resp_visit.status_code, 200)
        self.assertEqual(resp_visit.json()["status"], "REQUESTED")

        # Missing required payload fields should return 422 (not 404)
        resp_missing = self.client.post(
            "/api/v1/tools/callkaro/request_site_visit",
            json={"preferred_date": "Saturday"},
        )
        self.assertEqual(resp_missing.status_code, 422)

    def test_invalid_provider_rejected_and_http_error_returns_502(self) -> None:
        bad_provider = self.client.post(
            "/api/v1/calls",
            json={"lead_id": "LEAD-0001", "provider": "invalid_provider"},
        )
        self.assertEqual(bad_provider.status_code, 422)

        settings = get_settings()
        with (
            patch.object(settings, "callkaro_api_key", "ck-test-key"),
            patch.object(settings, "callkaro_agent_id", "ck-agent-1"),
            patch("bluepoint.adapters.callkaro.httpx.Client") as mock_client_cls,
        ):
            mock_client_cls.return_value.__enter__.return_value.post.side_effect = httpx.ConnectError(
                "network unreachable"
            )
            res = self.client.post(
                "/api/v1/calls",
                json={"lead_id": "LEAD-0001", "provider": "callkaro"},
            )
            self.assertEqual(res.status_code, 502)
            calls = self.client.get("/api/v1/calls").json()
            self.assertEqual(calls[0]["call_status"], "FAILED")
