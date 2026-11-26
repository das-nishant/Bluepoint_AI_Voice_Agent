"""CallKaro AI platform adapter (outbound call trigger + call_ended webhook mapping)."""

from __future__ import annotations

from typing import Any

import httpx
from sqlalchemy.orm import Session

from bluepoint.agent.prompt_renderer import build_runtime_variables
from bluepoint.config import get_settings
from bluepoint.db.models import CallModel, LeadModel
from bluepoint.schemas import (
    ActionResultItem,
    ActionStatus,
    ActionType,
    AgentConfigSchema,
    BudgetRange,
    CallInitiateResponse,
    CallOutcomeSchema,
    CallStatus,
    DoNotCallRequest,
    FitAssessment,
    LeadOutcome,
    PropertyRead,
    PurchaseIntent,
    QualificationData,
    TranscriptTurn,
)
from bluepoint.services.action_service import ActionService
from bluepoint.services.call_service import CallService
from bluepoint.services.property_service import PropertyService

from .base import VoiceProviderAdapter


class CallKaroConfigurationError(RuntimeError):
    """Raised when live CallKaro dialing is invoked without configured credentials."""


class CallKaroAdapter(VoiceProviderAdapter):
    """Adapter for CallKaro REST API (https://api.callkaro.ai) and webhooks."""

    provider_name = "callkaro"

    def __init__(self, db: Session, http_client: httpx.Client | None = None):
        self.db = db
        self.http_client = http_client

    def build_outbound_payload(
        self,
        *,
        call_id: str,
        correlation_id: str,
        lead: LeadModel,
        prop: PropertyRead,
        agent_id: str,
    ) -> dict[str, Any]:
        """Construct verified CallKaro POST /call/outbound JSON payload."""
        metadata = build_runtime_variables(lead, prop)
        metadata["call_id"] = call_id
        metadata["correlation_id"] = correlation_id
        return {
            "to_number": lead.phone,
            "agent_id": agent_id,
            "metadata": metadata,
        }

    def initiate_outbound_call(
        self,
        *,
        call_id: str,
        correlation_id: str,
        lead: LeadModel,
        prop: PropertyRead,
        agent_config: AgentConfigSchema,
        customer_script: list[str] | None = None,
        simulate_action_failure: bool = False,
        simulate_no_answer: bool = False,
    ) -> CallInitiateResponse:
        settings = get_settings()
        if not settings.callkaro_api_key or not settings.callkaro_agent_id:
            raise CallKaroConfigurationError(
                "CallKaro credentials missing: set CALLKARO_API_KEY and CALLKARO_AGENT_ID in .env "
                "or use VOICE_PROVIDER=local_sim for offline testing."
            )

        payload = self.build_outbound_payload(
            call_id=call_id,
            correlation_id=correlation_id,
            lead=lead,
            prop=prop,
            agent_id=settings.callkaro_agent_id,
        )
        url = f"{settings.callkaro_base_url.rstrip('/')}/call/outbound"
        headers = {
            "Content-Type": "application/json",
            "X-API-KEY": settings.callkaro_api_key,
        }

        if self.http_client is not None:
            resp = self.http_client.post(url, json=payload, headers=headers, timeout=15.0)
        else:
            with httpx.Client(timeout=15.0) as client:
                resp = client.post(url, json=payload, headers=headers)

        resp.raise_for_status()
        body = resp.json()
        provider_call_id = body.get("call_id") or body.get("callSid")

        call_model = self.db.get(CallModel, call_id)
        if call_model is not None:
            call_model.provider_call_id = provider_call_id
            call_model.call_status = CallStatus.INITIATED.value
            self.db.commit()

        return CallInitiateResponse(
            call_id=call_id,
            lead_id=lead.lead_id,
            property_id=prop.property_id,
            provider=self.provider_name,
            provider_call_id=provider_call_id,
            correlation_id=correlation_id,
            call_status=CallStatus.INITIATED,
            outcome=None,
            transcript=[],
        )

    def handle_call_ended_webhook(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Parse CallKaro call_ended webhook into CallOutcomeSchema and update DB."""
        event = payload.get("event")
        data = payload.get("data") or {}
        if event != "call_ended":
            return {"status": "ignored", "event": event}

        metadata = data.get("call_metadata") or {}
        provider_call_id = data.get("callSid") or data.get("call_id")
        call_id = metadata.get("call_id")

        call_model: CallModel | None = None
        if call_id:
            call_model = self.db.get(CallModel, call_id)
        if call_model is None and provider_call_id:
            call_model = self.db.query(CallModel).filter(CallModel.provider_call_id == provider_call_id).first()

        if call_model is None:
            raise KeyError(f"Unable to correlate CallKaro call_ended webhook (call_id={call_id}, callSid={provider_call_id}).")

        lead = self.db.get(LeadModel, call_model.lead_id)
        if lead is None:
            raise KeyError(f"Lead '{call_model.lead_id}' missing for CallKaro webhook.")

        prop = PropertyService(self.db).get_property(call_model.property_id)

        post_call = data.get("post_call") or {}
        budget_min = _to_int_or_none(post_call.get("budget_min"))
        budget_max = _to_int_or_none(post_call.get("budget_max"))
        intent_raw = str(post_call.get("purchase_intent") or "UNKNOWN").upper()
        intent = PurchaseIntent(intent_raw) if intent_raw in PurchaseIntent.__members__ else PurchaseIntent.UNKNOWN

        qualification = QualificationData(
            budget=BudgetRange(min=budget_min, max=budget_max, currency="INR")
            if (budget_min is not None or budget_max is not None)
            else None,
            configuration=post_call.get("preferred_configuration"),
            preferred_location=post_call.get("preferred_location"),
            purchase_timeline=post_call.get("purchase_timeline"),
            intent=intent,
            financing_preference=post_call.get("financing_preference"),
            site_visit_interest=post_call.get("site_visit_interest"),
            decision_context=post_call.get("decision_context"),
        )
        fit_result = PropertyService(self.db).assess_fit(prop, qualification)
        qualification.unknown_fields = fit_result.missing_fields

        raw_outcome = str(post_call.get("outcome") or "").upper()
        hangup_reason = str(data.get("hangup_reason") or "").upper()
        if raw_outcome in LeadOutcome.__members__:
            mapped_outcome = LeadOutcome(raw_outcome)
        elif hangup_reason in ("NO_ANSWER", "BUSY", "UNANSWERED"):
            mapped_outcome = LeadOutcome.NO_ANSWER
        else:
            mapped_outcome = LeadOutcome.POTENTIAL

        is_dnc = mapped_outcome == LeadOutcome.DO_NOT_CALL
        if is_dnc:
            ActionService(self.db).record_do_not_call(
                DoNotCallRequest(
                    lead_id=lead.lead_id,
                    call_id=call_model.call_id,
                    phone=lead.phone,
                    reason="callkaro_post_call_opt_out",
                    source="callkaro_webhook",
                    idempotency_key=f"dnc:webhook:{call_model.call_id}",
                )
            )

        functions_called = data.get("functions_called") or []
        actions_out: list[ActionResultItem] = []
        fn_action_map = {
            "request_site_visit": (ActionType.SITE_VISIT_REQUEST, ActionStatus.REQUESTED),
            "create_follow_up": (ActionType.FOLLOW_UP_TASK, ActionStatus.RECORDED),
            "record_do_not_call": (ActionType.DO_NOT_CALL, ActionStatus.RECORDED),
            "request_human_escalation": (ActionType.HUMAN_ESCALATION, ActionStatus.RECORDED),
        }
        dnc_via_function = False
        for fn in functions_called:
            fn_name = fn.get("name", "")
            ok = bool(fn.get("success", False))
            if fn_name in fn_action_map:
                action_type, ok_status = fn_action_map[fn_name]
                actions_out.append(
                    ActionResultItem(
                        type=action_type,
                        status=ok_status if ok else ActionStatus.FAILED,
                        reference=fn.get("reference"),
                    )
                )
                if fn_name == "record_do_not_call" and ok:
                    dnc_via_function = True

        if dnc_via_function and not is_dnc:
            is_dnc = True
            mapped_outcome = LeadOutcome.DO_NOT_CALL
            ActionService(self.db).record_do_not_call(
                DoNotCallRequest(
                    lead_id=lead.lead_id,
                    call_id=call_model.call_id,
                    phone=lead.phone,
                    reason="callkaro_midcall_dnc_function",
                    source="callkaro_webhook",
                    idempotency_key=f"dnc:webhook:{call_model.call_id}",
                )
            )

        # Parse CallKaro transcript (either string or turn list)
        raw_transcript = data.get("transcript") or data.get("transcription") or []
        turns: list[TranscriptTurn] = []
        if isinstance(raw_transcript, list):
            for t in raw_transcript:
                role = "agent" if t.get("role") == "agent" else "customer"
                turns.append(TranscriptTurn(role=role, text=t.get("text") or t.get("message") or ""))
        elif isinstance(raw_transcript, str) and raw_transcript.strip():
            turns.append(TranscriptTurn(role="system", text=raw_transcript.strip()))

        concerns_raw = post_call.get("customer_concerns")
        concerns = (
            [c.strip() for c in concerns_raw.split(",") if c.strip()]
            if isinstance(concerns_raw, str)
            else list(concerns_raw or [])
        )

        call_status = (
            CallStatus.NO_ANSWER
            if mapped_outcome == LeadOutcome.NO_ANSWER
            else (CallStatus.TERMINATED_OPT_OUT if is_dnc else CallStatus.COMPLETED)
        )
        summary = (
            data.get("disposition_reason")
            or f"CallKaro call {call_model.call_id} completed with outcome {mapped_outcome.value}."
        )
        if len(summary) < 10:
            summary = f"{summary} ({prop.property_name})"

        call_model.duration_seconds = max(0, _to_int_or_none(data.get("call_duration") or data.get("duration_seconds")) or 0)
        outcome_schema = CallOutcomeSchema(
            call_id=call_model.call_id,
            lead_id=lead.lead_id,
            property_id=prop.property_id,
            agent_version=str(data.get("versionId") or call_model.agent_version),
            call_status=call_status,
            outcome=mapped_outcome,
            fit_assessment=fit_result.fit,
            qualification=qualification,
            customer_concerns=concerns,
            actions=actions_out,
            do_not_call=is_dnc,
            summary=summary,
            human_follow_up_required=str(post_call.get("human_follow_up_required", "")).lower() == "true",
            transcript_reference=data.get("call_link"),
            recording_reference=data.get("recordingUrl"),
        )
        saved = CallService(self.db).save_outcome(outcome_schema, transcript=turns)
        return {"status": "processed", "call_id": saved.call_id, "outcome": saved.outcome.value if saved.outcome else None}


def _to_int_or_none(val: Any) -> int | None:
    if val is None or val == "":
        return None
    try:
        return int(float(val))
    except (TypeError, ValueError):
        return None
