"""Local deterministic voice simulator adapter for offline verification and QA."""

from sqlalchemy.orm import Session

from bluepoint.agent.runtime import ConversationRuntime
from bluepoint.db.models import LeadModel
from bluepoint.schemas import AgentConfigSchema, CallInitiateResponse, PropertyRead
from bluepoint.services.call_service import CallService

from .base import VoiceProviderAdapter


class LocalSimAdapter(VoiceProviderAdapter):
    """Runs end-to-end simulated voice conversations against real DB services."""

    provider_name = "local_sim"

    def __init__(self, db: Session):
        self.db = db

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
        script = customer_script or [
            "Yes, go ahead.",
            f"I'm looking for a 3 BHK in {prop.city}, budget around 75 lakh, buying within 3 months.",
            "Can we schedule a site visit this Saturday morning?",
        ]
        runtime = ConversationRuntime(self.db)
        transcript, outcome = runtime.run_conversation(
            call_id=call_id,
            lead=lead,
            prop=prop,
            config=agent_config,
            customer_script=script,
            simulate_action_failure=simulate_action_failure,
            simulate_no_answer=simulate_no_answer,
        )
        saved = CallService(self.db).save_outcome(outcome, transcript=transcript)
        return CallInitiateResponse(
            call_id=saved.call_id,
            lead_id=saved.lead_id,
            property_id=saved.property_id,
            provider=self.provider_name,
            provider_call_id=f"SIM-{saved.call_id}",
            correlation_id=correlation_id,
            call_status=saved.call_status,
            outcome=outcome,
            transcript=transcript,
        )
