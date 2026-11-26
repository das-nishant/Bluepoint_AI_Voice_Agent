"""Call outcome persistence and lead state synchronization (FR-15, FR-18)."""

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from bluepoint.db.models import CallModel, LeadModel
from bluepoint.schemas import (
    ActionResultItem,
    CallOutcomeSchema,
    CallRecordRead,
    CallStatus,
    DoNotCallRequest,
    FitAssessment,
    LeadOutcome,
    QualificationData,
    TranscriptTurn,
)
from bluepoint.services.action_service import ActionService


class CallService:
    """Manages call records, structured outcome persistence, and lead updates."""

    def __init__(self, db: Session):
        self.db = db

    def save_outcome(self, outcome: CallOutcomeSchema, transcript: list[TranscriptTurn] | None = None) -> CallRecordRead:
        """Persist CallOutcomeSchema onto CallModel and synchronize LeadModel qualification/status."""
        call = self.db.get(CallModel, outcome.call_id)
        if call is None:
            raise KeyError(f"Call '{outcome.call_id}' not found.")

        lead = self.db.get(LeadModel, outcome.lead_id)
        if lead is None:
            raise KeyError(f"Lead '{outcome.lead_id}' not found.")

        now = datetime.now(timezone.utc)
        call.call_status = outcome.call_status.value
        call.outcome = outcome.outcome.value
        call.fit_assessment = outcome.fit_assessment.value
        call.summary = outcome.summary
        call.extracted_qualification = outcome.qualification.model_dump(mode="json")
        call.customer_concerns = list(outcome.customer_concerns)
        call.action_results = [a.model_dump(mode="json") for a in outcome.actions]
        call.guardrail_events = list(outcome.guardrail_events)
        call.do_not_call = outcome.do_not_call
        call.human_follow_up_required = outcome.human_follow_up_required
        call.failure_reason = outcome.failure_reason
        call.transcript_reference = outcome.transcript_reference or f"local://transcripts/{call.call_id}.json"
        call.recording_reference = outcome.recording_reference
        call.ended_at = call.ended_at or now
        if transcript is not None:
            call.transcript_json = [t.model_dump(mode="json") for t in transcript]
            call.duration_seconds = max(call.duration_seconds, len(transcript) * 12)

        # Synchronize qualification fields back to Lead record
        q = outcome.qualification
        if q.budget:
            if q.budget.min is not None:
                lead.budget_min = q.budget.min
            if q.budget.max is not None:
                lead.budget_max = q.budget.max
            lead.budget_currency = q.budget.currency
        if q.configuration:
            lead.preferred_configuration = q.configuration
        if q.preferred_location:
            lead.preferred_location = q.preferred_location
        if q.purchase_timeline:
            lead.purchase_timeline = q.purchase_timeline
        lead.purchase_intent = q.intent.value
        if q.financing_preference:
            lead.financing_preference = q.financing_preference
        if q.site_visit_interest:
            lead.site_visit_interest = q.site_visit_interest
        if q.decision_context:
            lead.decision_context = q.decision_context

        if outcome.do_not_call or outcome.outcome == LeadOutcome.DO_NOT_CALL:
            ActionService(self.db).record_do_not_call(
                DoNotCallRequest(
                    lead_id=lead.lead_id,
                    call_id=call.call_id,
                    phone=lead.phone,
                    reason="call_outcome_do_not_call",
                    source="call_outcome",
                    wrong_number=(outcome.call_status == CallStatus.TERMINATED_WRONG_NUMBER),
                    idempotency_key=f"dnc:outcome:{call.call_id}",
                )
            )
        elif outcome.outcome not in (LeadOutcome.NO_ANSWER, LeadOutcome.FAILED):
            # Do not treat NO_ANSWER / FAILED as a customer rejection; keep meaningful prior status or set accurately
            lead.lead_status = outcome.outcome.value
        elif lead.lead_status == LeadOutcome.NEW.value:
            lead.lead_status = outcome.outcome.value

        self.db.commit()
        self.db.refresh(call)
        return self.to_read_model(call)

    def get_call(self, call_id: str) -> CallRecordRead:
        call = self.db.get(CallModel, call_id)
        if call is None:
            raise KeyError(f"Call '{call_id}' not found.")
        return self.to_read_model(call)

    def list_calls(self) -> list[CallRecordRead]:
        stmt = select(CallModel).order_by(CallModel.started_at.desc())
        return [self.to_read_model(c) for c in self.db.scalars(stmt).all()]

    @staticmethod
    def to_read_model(call: CallModel) -> CallRecordRead:
        qual = QualificationData.model_validate(call.extracted_qualification) if call.extracted_qualification else None
        return CallRecordRead(
            call_id=call.call_id,
            lead_id=call.lead_id,
            property_id=call.property_id,
            provider=call.provider,
            provider_call_id=call.provider_call_id,
            agent_version=call.agent_version,
            correlation_id=call.correlation_id,
            started_at=call.started_at,
            ended_at=call.ended_at,
            duration_seconds=call.duration_seconds,
            call_status=CallStatus(call.call_status),
            outcome=LeadOutcome(call.outcome) if call.outcome else None,
            fit_assessment=FitAssessment(call.fit_assessment or FitAssessment.UNKNOWN.value),
            transcript=[TranscriptTurn.model_validate(t) for t in (call.transcript_json or [])],
            transcript_reference=call.transcript_reference,
            recording_reference=call.recording_reference,
            summary=call.summary,
            qualification=qual,
            customer_concerns=list(call.customer_concerns or []),
            actions=[ActionResultItem.model_validate(a) for a in (call.action_results or [])],
            guardrail_events=list(call.guardrail_events or []),
            do_not_call=call.do_not_call,
            human_follow_up_required=call.human_follow_up_required,
            failure_reason=call.failure_reason,
        )
