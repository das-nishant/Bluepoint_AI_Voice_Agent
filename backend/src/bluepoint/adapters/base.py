"""Abstract VoiceProviderAdapter isolating vendor-specific telephony/API logic (Section 9.2)."""

from abc import ABC, abstractmethod

from bluepoint.db.models import LeadModel
from bluepoint.schemas import AgentConfigSchema, CallInitiateResponse, PropertyRead


class VoiceProviderAdapter(ABC):
    """Port interface between Bluepoint domain logic and any voice AI provider."""

    provider_name: str

    @abstractmethod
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
        """Initiate an outbound call after eligibility checks have already passed."""
