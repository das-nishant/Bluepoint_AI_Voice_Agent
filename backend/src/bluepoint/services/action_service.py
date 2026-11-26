"""Idempotent downstream business actions with strict status integrity (FR-13..FR-16)."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from bluepoint.db.models import (
    ActionAuditModel,
    ConsentAuditModel,
    LeadModel,
    PropertyModel,
    SuppressionEntryModel,
)
from bluepoint.schemas import (
    ActionResponse,
    ActionStatus,
    ActionType,
    DoNotCallRequest,
    FollowUpRequest,
    HumanEscalationRequest,
    LeadOutcome,
    SiteVisitRequest,
)


class ActionService:
    """Executes real, idempotent business actions and records full audit trails."""

    def __init__(self, db: Session):
        self.db = db

    def _find_idempotent(self, action_type: str, idempotency_key: str) -> ActionAuditModel | None:
        stmt = select(ActionAuditModel).where(
            ActionAuditModel.action_type == action_type,
            ActionAuditModel.idempotency_key == idempotency_key,
        )
        return self.db.scalar(stmt)

    def _to_response(self, record: ActionAuditModel, replay: bool) -> ActionResponse:
        return ActionResponse(
            action_id=record.action_id,
            idempotency_key=record.idempotency_key,
            action_type=ActionType(record.action_type),
            status=ActionStatus(record.result_status),
            reference=record.provider_reference,
            spoken_guidance=record.spoken_guidance or "",
            idempotent_replay=replay,
            error_details=record.error_details,
            payload=record.request_payload or {},
            created_at=record.created_at,
        )

    def create_site_visit_request(self, req: SiteVisitRequest) -> ActionResponse:
        """Create a site visit REQUESTED record (never CONFIRMED without booking engine confirmation)."""
        existing = self._find_idempotent(ActionType.SITE_VISIT_REQUEST.value, req.idempotency_key)
        if existing is not None:
            return self._to_response(existing, replay=True)

        lead = self.db.get(LeadModel, req.lead_id)
        if lead is None:
            raise KeyError(f"Lead '{req.lead_id}' not found.")
        prop = self.db.get(PropertyModel, req.property_id)
        if prop is None:
            raise KeyError(f"Property '{req.property_id}' not found.")

        action_id = f"ACT-{uuid.uuid4().hex[:10].upper()}"
        now = datetime.now(timezone.utc)

        if not req.customer_confirmed:
            record = ActionAuditModel(
                action_id=action_id,
                idempotency_key=req.idempotency_key,
                call_id=req.call_id,
                lead_id=req.lead_id,
                action_type=ActionType.SITE_VISIT_REQUEST.value,
                request_payload=req.model_dump(mode="json"),
                result_status=ActionStatus.FAILED.value,
                provider_reference=None,
                spoken_guidance="Site visit was not requested because customer confirmation was not provided.",
                error_details="customer_confirmed must be true before creating a site visit request.",
                created_at=now,
            )
            self.db.add(record)
            self.db.commit()
            return self._to_response(record, replay=False)

        if req.simulate_failure:
            record = ActionAuditModel(
                action_id=action_id,
                idempotency_key=req.idempotency_key,
                call_id=req.call_id,
                lead_id=req.lead_id,
                action_type=ActionType.SITE_VISIT_REQUEST.value,
                request_payload=req.model_dump(mode="json"),
                result_status=ActionStatus.FAILED.value,
                provider_reference=None,
                spoken_guidance=(
                    "Do NOT tell the customer the visit is booked. Apologize briefly, explain the visit "
                    "scheduling service could not confirm the request right now, and arrange a human callback."
                ),
                error_details="Simulated scheduling service timeout/unavailable (503).",
                created_at=now,
            )
            self.db.add(record)
            self.db.commit()
            return self._to_response(record, replay=False)

        visit_ref = f"VISIT-REQ-{uuid.uuid4().hex[:6].upper()}"
        slot_desc = " ".join(x for x in [req.preferred_date, req.preferred_slot] if x) or "preferred upcoming slot"
        record = ActionAuditModel(
            action_id=action_id,
            idempotency_key=req.idempotency_key,
            call_id=req.call_id,
            lead_id=req.lead_id,
            action_type=ActionType.SITE_VISIT_REQUEST.value,
            request_payload=req.model_dump(mode="json"),
            result_status=ActionStatus.REQUESTED.value,
            provider_reference=visit_ref,
            spoken_guidance=(
                f"Inform the customer that their site visit request ({visit_ref}) for {prop.property_name} "
                f"({slot_desc}) has been submitted as REQUESTED and our sales coordinator will confirm the slot."
            ),
            error_details=None,
            created_at=now,
        )
        lead.site_visit_interest = "Interested"
        if lead.lead_status not in (LeadOutcome.DO_NOT_CALL.value,):
            lead.lead_status = LeadOutcome.SITE_VISIT_REQUESTED.value

        self.db.add(record)
        self.db.commit()
        return self._to_response(record, replay=False)

    def create_follow_up(self, req: FollowUpRequest) -> ActionResponse:
        """Create an agreed follow-up task with idempotency protection."""
        existing = self._find_idempotent(ActionType.FOLLOW_UP_TASK.value, req.idempotency_key)
        if existing is not None:
            return self._to_response(existing, replay=True)

        lead = self.db.get(LeadModel, req.lead_id)
        if lead is None:
            raise KeyError(f"Lead '{req.lead_id}' not found.")

        action_id = f"ACT-{uuid.uuid4().hex[:10].upper()}"
        now = datetime.now(timezone.utc)

        if not req.customer_agreed or req.simulate_failure:
            err = (
                "Customer did not agree to follow-up."
                if not req.customer_agreed
                else "Simulated follow-up task service failure."
            )
            record = ActionAuditModel(
                action_id=action_id,
                idempotency_key=req.idempotency_key,
                call_id=req.call_id,
                lead_id=req.lead_id,
                action_type=ActionType.FOLLOW_UP_TASK.value,
                request_payload=req.model_dump(mode="json"),
                result_status=ActionStatus.FAILED.value,
                provider_reference=None,
                spoken_guidance="Do not claim a follow-up is scheduled; explain it could not be saved.",
                error_details=err,
                created_at=now,
            )
            self.db.add(record)
            self.db.commit()
            return self._to_response(record, replay=False)

        task_ref = f"TASK-FU-{uuid.uuid4().hex[:6].upper()}"
        when_text = req.scheduled_for or "next available sales desk window"
        record = ActionAuditModel(
            action_id=action_id,
            idempotency_key=req.idempotency_key,
            call_id=req.call_id,
            lead_id=req.lead_id,
            action_type=ActionType.FOLLOW_UP_TASK.value,
            request_payload=req.model_dump(mode="json"),
            result_status=ActionStatus.RECORDED.value,
            provider_reference=task_ref,
            spoken_guidance=f"Confirm follow-up request {task_ref} is logged for {when_text} regarding {req.topic}.",
            error_details=None,
            created_at=now,
        )
        if lead.lead_status == LeadOutcome.NEW.value:
            lead.lead_status = LeadOutcome.FOLLOW_UP_REQUESTED.value

        self.db.add(record)
        self.db.commit()
        return self._to_response(record, replay=False)

    def record_do_not_call(self, req: DoNotCallRequest) -> ActionResponse:
        """Persist durable opt-out / wrong-number suppression on lead, phone table, and consent audit."""
        idem = req.idempotency_key or f"dnc:{req.lead_id}:{req.call_id or 'direct'}:{'wrong' if req.wrong_number else 'optout'}"
        existing = self._find_idempotent(ActionType.DO_NOT_CALL.value, idem)
        if existing is not None:
            return self._to_response(existing, replay=True)

        lead = self.db.get(LeadModel, req.lead_id)
        if lead is None:
            raise KeyError(f"Lead '{req.lead_id}' not found.")

        phone = req.phone or lead.phone
        now = datetime.now(timezone.utc)
        action_id = f"ACT-{uuid.uuid4().hex[:10].upper()}"
        supp_ref = f"DNC-{uuid.uuid4().hex[:6].upper()}"

        # Update lead record deterministically
        lead.do_not_call = True
        if req.wrong_number:
            lead.wrong_number_flagged = True
            lead.contact_permission_status = "REVOKED"
        else:
            lead.contact_permission_status = "REVOKED"
            lead.lead_status = LeadOutcome.DO_NOT_CALL.value

        # Ensure durable phone-level suppression entry
        existing_supp = self.db.scalar(
            select(SuppressionEntryModel).where(
                SuppressionEntryModel.phone == phone,
                SuppressionEntryModel.active.is_(True),
            )
        )
        if existing_supp is None:
            self.db.add(
                SuppressionEntryModel(
                    phone=phone,
                    lead_id=lead.lead_id,
                    reason="WRONG_NUMBER" if req.wrong_number else req.reason,
                    source=req.source,
                    call_id=req.call_id,
                    active=True,
                    created_at=now,
                )
            )

        # Record ConsentAudit entry
        self.db.add(
            ConsentAuditModel(
                event_id=f"CONSENT-{uuid.uuid4().hex[:12].upper()}",
                lead_id=lead.lead_id,
                call_id=req.call_id,
                event_type="WRONG_NUMBER" if req.wrong_number else "OPT_OUT",
                allowed=False,
                reason=req.reason,
                permission_source=req.source,
                permission_version="v1.0",
                channel="voice",
                purpose="suppression_enforcement",
                status="SUPPRESSED",
                created_at=now,
            )
        )

        record = ActionAuditModel(
            action_id=action_id,
            idempotency_key=idem,
            call_id=req.call_id,
            lead_id=req.lead_id,
            action_type=ActionType.DO_NOT_CALL.value,
            request_payload=req.model_dump(mode="json"),
            result_status=ActionStatus.RECORDED.value,
            provider_reference=supp_ref,
            spoken_guidance=(
                "Stop all sales discussion immediately. Confirm their number is suppressed from further calls and end politely."
            ),
            error_details=None,
            created_at=now,
        )
        self.db.add(record)
        self.db.commit()
        return self._to_response(record, replay=False)

    def create_human_escalation(self, req: HumanEscalationRequest) -> ActionResponse:
        """Create a human specialist follow-up escalation record."""
        idem = req.idempotency_key or f"esc:{req.lead_id}:{req.call_id or uuid.uuid4().hex[:6]}"
        existing = self._find_idempotent(ActionType.HUMAN_ESCALATION.value, idem)
        if existing is not None:
            return self._to_response(existing, replay=True)

        lead = self.db.get(LeadModel, req.lead_id)
        if lead is None:
            raise KeyError(f"Lead '{req.lead_id}' not found.")

        now = datetime.now(timezone.utc)
        action_id = f"ACT-{uuid.uuid4().hex[:10].upper()}"
        esc_ref = f"ESC-{uuid.uuid4().hex[:6].upper()}"

        record = ActionAuditModel(
            action_id=action_id,
            idempotency_key=idem,
            call_id=req.call_id,
            lead_id=req.lead_id,
            action_type=ActionType.HUMAN_ESCALATION.value,
            request_payload=req.model_dump(mode="json"),
            result_status=ActionStatus.RECORDED.value,
            provider_reference=esc_ref,
            spoken_guidance=f"Assure the customer a human property specialist will follow up (Ref: {esc_ref}).",
            error_details=None,
            created_at=now,
        )
        self.db.add(record)
        self.db.commit()
        return self._to_response(record, replay=False)
