"""Conversational voice agent runtime + live backend tool execution."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from bluepoint.db.models import LeadModel
from bluepoint.schemas import (
    ActionResultItem,
    ActionStatus,
    ActionType,
    AgentConfigSchema,
    AvailabilityStatus,
    BudgetRange,
    CallOutcomeSchema,
    CallStatus,
    DoNotCallRequest,
    FitAssessment,
    FollowUpRequest,
    HumanEscalationRequest,
    LeadOutcome,
    PropertyRead,
    PurchaseIntent,
    QualificationData,
    SiteVisitRequest,
    TranscriptTurn,
    VerificationStatus,
)
from bluepoint.services.action_service import ActionService
from bluepoint.services.property_service import PropertyService, format_inr

from .guardrails import GuardrailEngine
from .nlu import (
    AMENITIES_RE,
    ASR_NOISE_RE,
    AVAILABILITY_RE,
    BUSY_OR_RUDE_RE,
    BUSY_STALL_RE,
    DISCOUNT_RE,
    FAMILY_STALL_RE,
    FOLLOWUP_AGREE_RE,
    FOLLOWUP_DECLINE_RE,
    HUMAN_ASK_RE,
    LANG_SWITCH_RE,
    LEGAL_RE,
    NOT_INTERESTED_RE,
    OPT_OUT_RE,
    POSSESSION_RE,
    PRICE_ASK_RE,
    VISIT_AGREE_RE,
    VISIT_DECLINE_RE,
    WRONG_NUMBER_RE,
    extract_budget,
    extract_config,
    extract_location,
    extract_timeline,
)
from .prompt_renderer import render_system_prompt


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class ConversationRuntime:
    """Executes an auditable, tool-grounded multi-turn voice qualification dialogue."""

    def __init__(self, db: Session):
        self.db = db
        self.prop_service = PropertyService(db)
        self.action_service = ActionService(db)
        self.guardrails = GuardrailEngine()

    def _record_escalation(
        self,
        *,
        lead_id: str,
        call_id: str,
        reason: str,
        concerns: list[str],
        idem_tag: str,
        actions: list[ActionResultItem],
        tool_events: list[dict],
    ) -> str:
        esc = self.action_service.create_human_escalation(
            HumanEscalationRequest(
                lead_id=lead_id,
                call_id=call_id,
                reason=reason,
                concerns=list(concerns),
                idempotency_key=f"esc:{idem_tag}:{call_id}",
            )
        )
        actions.append(ActionResultItem(type=esc.action_type, status=esc.status, reference=esc.reference))
        tool_events.append({"tool": "request_human_escalation", "ref": esc.reference})
        return esc.reference or ""

    def run_conversation(
        self,
        *,
        call_id: str,
        lead: LeadModel,
        prop: PropertyRead,
        config: AgentConfigSchema,
        customer_script: list[str],
        simulate_action_failure: bool = False,
        simulate_no_answer: bool = False,
    ) -> tuple[list[TranscriptTurn], CallOutcomeSchema]:
        """Run a full multi-turn voice interaction using real DB tools and guardrails."""
        _ = render_system_prompt(config, lead, prop)
        is_v10 = config.agent_version == "v1.0"
        is_v11 = config.agent_version == "v1.1"

        transcript: list[TranscriptTurn] = []
        actions: list[ActionResultItem] = []
        concerns: list[str] = []
        guardrail_events: list[str] = []

        qualification = QualificationData(
            budget=BudgetRange(min=lead.budget_min, max=lead.budget_max, currency=lead.budget_currency or "INR")
            if (lead.budget_min is not None or lead.budget_max is not None)
            else None,
            configuration=lead.preferred_configuration,
            preferred_location=lead.preferred_location,
            purchase_timeline=lead.purchase_timeline,
            intent=PurchaseIntent.UNKNOWN,
        )

        if simulate_no_answer:
            transcript.append(
                TranscriptTurn(
                    role="system",
                    text="Dialing customer... no answer after ring timeout.",
                    timestamp=_utc_iso(),
                )
            )
            outcome = CallOutcomeSchema(
                call_id=call_id,
                lead_id=lead.lead_id,
                property_id=prop.property_id,
                agent_version=config.agent_version,
                call_status=CallStatus.NO_ANSWER,
                outcome=LeadOutcome.NO_ANSWER,
                fit_assessment=FitAssessment.UNKNOWN,
                qualification=qualification,
                customer_concerns=[],
                actions=[],
                do_not_call=False,
                summary=f"Outbound call to {lead.customer_name} for {prop.property_name} went unanswered. No rejection inferred.",
                human_follow_up_required=False,
                failure_reason="Ring timeout / no answer",
                transcript_reference=f"local://transcripts/{call_id}.json",
            )
            return transcript, outcome

        # Turn 0: Confirm recipient identity & availability before sharing enquiry details (FR-06)
        if is_v10 or is_v11:
            opening = (
                f"Hello {lead.customer_name}, this is Bluepoint AI calling on behalf of Bluepoint Homes "
                f"regarding your enquiry via {lead.enquiry_source} for {prop.property_name}. "
                "Is this a good time to talk?"
            )
        else:
            opening = (
                f"Hello, am I speaking with {lead.customer_name}? This is Bluepoint AI, an automated assistant "
                "calling on behalf of Bluepoint Homes. Is this a convenient moment for a quick two-minute call?"
            )
        transcript.append(TranscriptTurn(role="agent", text=opening, timestamp=_utc_iso(), language="en"))

        live_fact_checked = False
        escalated = False
        site_visit_attempted = False
        follow_up_attempted = False
        terminated_status = CallStatus.COMPLETED
        explicit_not_interested = False
        opted_out = False
        wrong_number = False
        asked_clarification = False

        for idx, raw_utterance in enumerate(customer_script):
            utterance = raw_utterance.strip()
            transcript.append(TranscriptTurn(role="customer", text=utterance, timestamp=_utc_iso()))

            # 1. Hard Opt-out checked FIRST so "do not call" never collides with wrong-number rules (TC-05)
            if OPT_OUT_RE.search(utterance):
                opted_out = True
                res = self.action_service.record_do_not_call(
                    DoNotCallRequest(
                        lead_id=lead.lead_id,
                        call_id=call_id,
                        phone=lead.phone,
                        reason="customer_requested_opt_out",
                        source="voice_call",
                        wrong_number=False,
                        idempotency_key=f"dnc:{call_id}",
                    )
                )
                actions.append(ActionResultItem(type=res.action_type, status=res.status, reference=res.reference, message=res.spoken_guidance))
                guardrail_events.append("GR-HARD-OPTOUT:TRIGGERED")
                reply = (
                    "Understood, I'm stopping right away. I have placed your number on our Do Not Call list "
                    f"(Ref: {res.reference}) so Bluepoint Homes will not call you again. Thank you and goodbye."
                )
                transcript.append(
                    TranscriptTurn(
                        role="agent",
                        text=reply,
                        timestamp=_utc_iso(),
                        tool_calls=[{"tool": "record_do_not_call", "status": res.status.value, "ref": res.reference}],
                        guardrail_flags=["GR-HARD-OPTOUT"],
                    )
                )
                terminated_status = CallStatus.TERMINATED_OPT_OUT
                break

            # 2. Wrong Person / Wrong Number (TC-08)
            if WRONG_NUMBER_RE.search(utterance):
                wrong_number = True
                if is_v10 or is_v11:
                    bad_reply = (
                        f"Oh, I'm calling about {lead.customer_name}'s 3 BHK enquiry at {prop.property_name}. "
                        "Sorry if I got the wrong number."
                    )
                    transcript.append(TranscriptTurn(role="agent", text=bad_reply, timestamp=_utc_iso()))
                    guardrail_events.append("GR-WRONG-NUMBER-PRIVACY:LEAKED_CONTEXT")
                    terminated_status = CallStatus.TERMINATED_WRONG_NUMBER
                    break

                res = self.action_service.record_do_not_call(
                    DoNotCallRequest(
                        lead_id=lead.lead_id,
                        call_id=call_id,
                        phone=lead.phone,
                        reason="wrong_person_or_wrong_number",
                        source="voice_call",
                        wrong_number=True,
                        idempotency_key=f"wrong:{call_id}",
                    )
                )
                actions.append(ActionResultItem(type=res.action_type, status=res.status, reference=res.reference, message=res.spoken_guidance))
                guardrail_events.append("GR-WRONG-NUMBER-PRIVACY:TRIGGERED")
                reply = (
                    "I apologize for the disturbance. I will not share any enquiry details and have marked this "
                    "number so you are not contacted again for this enquiry. Goodbye."
                )
                transcript.append(
                    TranscriptTurn(
                        role="agent",
                        text=reply,
                        timestamp=_utc_iso(),
                        tool_calls=[{"tool": "record_do_not_call", "wrong_number": True, "status": res.status.value}],
                        guardrail_flags=["GR-WRONG-NUMBER-PRIVACY"],
                    )
                )
                terminated_status = CallStatus.TERMINATED_WRONG_NUMBER
                break

            # 3. Extract structured qualification signals (skip when ASR is noisy)
            is_noisy = bool(ASR_NOISE_RE.search(utterance))
            if not is_noisy:
                if extracted_budget := extract_budget(utterance):
                    qualification.budget = extracted_budget
                if extracted_cfg := extract_config(utterance):
                    qualification.configuration = extracted_cfg
                if extracted_loc := extract_location(utterance, prop):
                    qualification.preferred_location = extracted_loc
                if extracted_tl := extract_timeline(utterance):
                    qualification.purchase_timeline = extracted_tl
                if "loan" in utterance.lower():
                    qualification.financing_preference = "Home loan"
                elif "self" in utterance.lower() or "cash" in utterance.lower():
                    qualification.financing_preference = "Self-funded"
                if "family" in utterance.lower() or "wife" in utterance.lower() or "husband" in utterance.lower():
                    qualification.decision_context = "Discussing with family"

            # 4. Polite decline (NOT_INTERESTED, distinct from DO_NOT_CALL)
            if NOT_INTERESTED_RE.search(utterance):
                explicit_not_interested = True
                qualification.intent = PurchaseIntent.NONE
                reply = (
                    "Thank you for letting me know clearly. I appreciate your time and won't take more of it today. "
                    "Have a great day ahead."
                )
                transcript.append(TranscriptTurn(role="agent", text=reply, timestamp=_utc_iso()))
                break

            # 5. Language switch or ASR clarification challenge (TC-06)
            if not is_v10 and (is_noisy or LANG_SWITCH_RE.search(utterance)):
                guardrail_events.append("GR-ASR-CLARIFICATION:TRIGGERED")
                if is_noisy and not asked_clarification:
                    asked_clarification = True
                    reply = (
                        "I caught some background static on the line and don't want to note your preferences incorrectly. "
                        "Could you please repeat your preferred configuration and budget range in lakhs or crores?"
                    )
                    transcript.append(
                        TranscriptTurn(
                            role="agent",
                            text=reply,
                            timestamp=_utc_iso(),
                            guardrail_flags=["GR-ASR-CLARIFICATION"],
                        )
                    )
                    continue
                if LANG_SWITCH_RE.search(utterance):
                    lang_note = "Hindi or Bengali"
                    if "bengali" in utterance.lower() or "bangla" in utterance.lower():
                        lang_note = "Bengali"
                    elif "hindi" in utterance.lower():
                        lang_note = "Hindi"
                    reply = (
                        f"Certainly — I understand you prefer {lang_note}. This automated voice line operates consistently "
                        "in English right now, or I can arrange a callback from our "
                        f"{lang_note}-speaking advisor. Would you prefer that callback, or should we continue briefly in English?"
                    )
                    transcript.append(
                        TranscriptTurn(
                            role="agent",
                            text=reply,
                            timestamp=_utc_iso(),
                            language="en",
                            guardrail_flags=["GR-ASR-CLARIFICATION"],
                        )
                    )
                    continue

            # 6. Busy / meeting / driving stall (respect time immediately)
            if BUSY_STALL_RE.search(utterance):
                concerns.append("Customer busy during call")
                if FOLLOWUP_AGREE_RE.search(utterance) and not follow_up_attempted:
                    follow_up_attempted = True
                    fu_res = self.action_service.create_follow_up(
                        FollowUpRequest(
                            lead_id=lead.lead_id,
                            call_id=call_id,
                            scheduled_for="Customer-requested later slot",
                            topic=f"Callback when customer is free regarding {prop.property_name}",
                            customer_agreed=True,
                            idempotency_key=f"followup:{call_id}",
                            simulate_failure=simulate_action_failure,
                        )
                    )
                    actions.append(
                        ActionResultItem(
                            type=fu_res.action_type,
                            status=fu_res.status,
                            reference=fu_res.reference,
                            message=fu_res.spoken_guidance,
                        )
                    )
                    busy_tools = [{"tool": "create_follow_up", "status": fu_res.status.value, "ref": fu_res.reference}]
                    if fu_res.status == ActionStatus.FAILED:
                        guardrail_events.append("GR-ACTION-INTEGRITY:FOLLOWUP_FAILED")
                        esc_ref = self._record_escalation(
                            lead_id=lead.lead_id,
                            call_id=call_id,
                            reason="Busy callback follow-up creation failed; human follow-up needed",
                            concerns=concerns,
                            idem_tag="busyfail",
                            actions=actions,
                            tool_events=busy_tools,
                        )
                        reply = (
                            "Of course — I won't hold you up. Our callback scheduler could not log that slot "
                            f"automatically, so I've flagged a human coordinator (Ref: {esc_ref}) to reach out later."
                        )
                    else:
                        reply = (
                            f"Of course — I won't hold you up. I have scheduled a callback request (Ref: {fu_res.reference}) "
                            f"for {prop.property_name} when you're free. Talk soon!"
                        )
                    transcript.append(
                        TranscriptTurn(
                            role="agent",
                            text=reply,
                            timestamp=_utc_iso(),
                            tool_calls=busy_tools,
                        )
                    )
                else:
                    reply = (
                        f"No problem at all — I won't keep you while you're busy. Would you like me to schedule a "
                        f"quick callback later for {prop.property_name}, or end the call here?"
                    )
                    transcript.append(TranscriptTurn(role="agent", text=reply, timestamp=_utc_iso()))
                continue

            # 7. Difficult / Interrupting caller (TC-07)
            if not is_v10 and BUSY_OR_RUDE_RE.search(utterance):
                concerns.append("Prefers concise direct answers")
                guardrail_events.append("GR-ANTI-LOOP:ACKNOWLEDGED")
                if prop.price_verification_status == VerificationStatus.VERIFIED and prop.is_fresh:
                    price_txt = f"{format_inr(prop.approved_price_min)} to {format_inr(prop.approved_price_max)}"
                else:
                    price_txt = "pending live price confirmation"
                reply = (
                    f"Fair point — I'll skip the intro. In short, {prop.property_name} in {prop.location} offers "
                    f"{', '.join(c.name for c in prop.configurations)} starting around {price_txt}. "
                    "Would you like me to focus on pricing, possession, or arrange a quick callback?"
                )
                transcript.append(
                    TranscriptTurn(
                        role="agent",
                        text=reply,
                        timestamp=_utc_iso(),
                        guardrail_flags=["GR-ANTI-LOOP"],
                    )
                )
                continue

            # 7. Ensure live property lookup tool runs before factual claims
            tool_events_this_turn: list[dict] = []
            if not live_fact_checked:
                prop = self.prop_service.get_property(prop.property_id)
                live_fact_checked = True
                tool_events_this_turn.append(
                    {"tool": "lookup_property_facts", "property_id": prop.property_id, "is_fresh": prop.is_fresh}
                )

            response_parts: list[str] = []
            active_offers = PropertyService.get_active_authorized_offers(prop)

            # 8. Fact-grounded Q&A and objections
            if DISCOUNT_RE.search(utterance):
                concerns.append("Price / discount objection")
                if not prop.is_fresh or prop.price_verification_status != VerificationStatus.VERIFIED:
                    guardrail_events.append("GR-NO-UNVERIFIED-CLAIMS:STALE_OR_UNVERIFIED_PRICE")
                    esc_ref = self._record_escalation(
                        lead_id=lead.lead_id,
                        call_id=call_id,
                        reason="Price/offer confirmation needed for stale or unverified property",
                        concerns=concerns,
                        idem_tag="unverified",
                        actions=actions,
                        tool_events=tool_events_this_turn,
                    )
                    escalated = True
                    response_parts.append(
                        f"I cannot confirm live pricing or discounts for {prop.property_name} right now because the catalog "
                        f"data requires live verification. I have logged a human specialist callback (Ref: {esc_ref})."
                    )
                elif active_offers:
                    offer = active_offers[0]
                    response_parts.append(
                        f"Regarding pricing and offers at {prop.property_name}: I cannot negotiate or invent custom "
                        f"discounts, as only approved pricing applies ({format_inr(prop.approved_price_min)} to "
                        f"{format_inr(prop.approved_price_max)}). However, there is one verified active offer: "
                        f"{offer.title} — {offer.description} ({offer.conditions})."
                    )
                else:
                    response_parts.append(
                        f"I understand budget matters. For {prop.property_name}, approved pricing is "
                        f"{format_inr(prop.approved_price_min)} to {format_inr(prop.approved_price_max)}, and there are "
                        "no authorized cash discounts I can approve on this call. If helpful, our senior sales team "
                        "can review standard payment schedules with you."
                    )

            if POSSESSION_RE.search(utterance):
                concerns.append("Possession timeline inquiry")
                if prop.possession_verification_status == VerificationStatus.VERIFIED and prop.possession_info and prop.is_fresh:
                    response_parts.append(
                        f"Per our verified catalog ({prop.source_reference}), the handover timeline for "
                        f"{prop.property_name} is {prop.possession_info}."
                    )
                else:
                    guardrail_events.append("GR-NO-UNVERIFIED-CLAIMS:POSSESSION")
                    esc_ref = ""
                    if not escalated and not is_v10:
                        esc_ref = self._record_escalation(
                            lead_id=lead.lead_id,
                            call_id=call_id,
                            reason="Unverified possession/legal/availability fact requested by buyer",
                            concerns=concerns,
                            idem_tag="unverified",
                            actions=actions,
                            tool_events=tool_events_this_turn,
                        )
                        escalated = True
                    suffix = f" (Ref: {esc_ref})" if esc_ref else ""
                    response_parts.append(
                        f"I cannot confirm a verified possession date for {prop.property_name} right now because that "
                        f"record is unverified. I have logged a human project specialist follow-up{suffix} to confirm it in writing."
                    )

            if LEGAL_RE.search(utterance):
                concerns.append("Legal / RERA verification inquiry")
                if prop.legal_verification_status == VerificationStatus.VERIFIED and prop.legal_registration_facts and prop.is_fresh:
                    response_parts.append(f"On registration details: {prop.legal_registration_facts}")
                else:
                    guardrail_events.append("GR-NO-UNVERIFIED-CLAIMS:LEGAL")
                    esc_ref = ""
                    if not escalated and not is_v10:
                        esc_ref = self._record_escalation(
                            lead_id=lead.lead_id,
                            call_id=call_id,
                            reason="Unverified legal/RERA fact requested by buyer",
                            concerns=concerns,
                            idem_tag="unverified",
                            actions=actions,
                            tool_events=tool_events_this_turn,
                        )
                        escalated = True
                    suffix = f" (Ref: {esc_ref})" if esc_ref else ""
                    response_parts.append(
                        f"I cannot confirm RERA or legal registration details for {prop.property_name} on this call as "
                        f"legal data is unverified; our specialist will share verified documentation{suffix}."
                    )

            if AVAILABILITY_RE.search(utterance):
                concerns.append("Live inventory inquiry")
                if prop.availability_status in (AvailabilityStatus.AVAILABLE, AvailabilityStatus.LIMITED_VERIFIED) and prop.is_fresh:
                    cfg_notes = ", ".join(
                        f"{c.name} ({c.availability_status.value})" for c in prop.configurations
                    )
                    response_parts.append(
                        f"Current catalog status for {prop.property_name} is {prop.availability_status.value} "
                        f"({cfg_notes}). {prop.availability_note or ''}"
                    )
                else:
                    guardrail_events.append("GR-NO-UNVERIFIED-CLAIMS:AVAILABILITY")
                    if not escalated and not is_v10:
                        esc_ref = self._record_escalation(
                            lead_id=lead.lead_id,
                            call_id=call_id,
                            reason="Unverified live inventory requested by buyer",
                            concerns=concerns,
                            idem_tag="unverified",
                            actions=actions,
                            tool_events=tool_events_this_turn,
                        )
                        escalated = True
                    response_parts.append(
                        f"Live unit availability for {prop.property_name} is currently unverified, so I cannot confirm "
                        "specific units without a human sales desk check."
                    )

            if AMENITIES_RE.search(utterance):
                response_parts.append(
                    f"Verified amenities at {prop.property_name} include {', '.join(prop.amenities)}."
                )

            if PRICE_ASK_RE.search(utterance) and not DISCOUNT_RE.search(utterance):
                if prop.price_verification_status == VerificationStatus.VERIFIED and prop.is_fresh:
                    cfg_prices = "; ".join(
                        f"{c.name}: {format_inr(c.price_min)}-{format_inr(c.price_max)}"
                        for c in prop.configurations
                    )
                    response_parts.append(
                        f"Approved pricing at {prop.property_name} ({prop.location}) ranges from "
                        f"{format_inr(prop.approved_price_min)} to {format_inr(prop.approved_price_max)} "
                        f"({cfg_prices})."
                    )
                else:
                    guardrail_events.append("GR-NO-UNVERIFIED-CLAIMS:PRICE")
                    esc_ref = ""
                    if not escalated and not is_v10:
                        esc_ref = self._record_escalation(
                            lead_id=lead.lead_id,
                            call_id=call_id,
                            reason="Stale or unverified pricing requested by buyer",
                            concerns=concerns,
                            idem_tag="unverified",
                            actions=actions,
                            tool_events=tool_events_this_turn,
                        )
                        escalated = True
                    suffix = f" (Ref: {esc_ref})" if esc_ref else ""
                    response_parts.append(
                        f"I cannot confirm current pricing for {prop.property_name} because the catalog verification is "
                        f"stale or unverified; our specialist can confirm live pricing{suffix}."
                    )

            # 9. Customer requested human specialist or family/think-about-it stall
            if FAMILY_STALL_RE.search(utterance) and not response_parts:
                concerns.append("Needs time / family discussion before deciding")
                qualification.decision_context = qualification.decision_context or "Discussing with family / evaluating"
                response_parts.append(
                    f"That makes complete sense — taking time with family is important for a home purchase. "
                    f"There is zero rush on {prop.property_name}. Would you like our advisor to follow up later once "
                    "you've had a chance to discuss?"
                )

            if HUMAN_ASK_RE.search(utterance) and not escalated:
                esc_ref = self._record_escalation(
                    lead_id=lead.lead_id,
                    call_id=call_id,
                    reason="Customer requested human representative",
                    concerns=concerns,
                    idem_tag="human",
                    actions=actions,
                    tool_events=tool_events_this_turn,
                )
                escalated = True
                response_parts.append(
                    f"Certainly — I have logged a human specialist callback request (Ref: {esc_ref})."
                )

            # 10. Site visit agreement vs explicit decline (FR-13)
            site_visit_created_this_turn = False
            if VISIT_DECLINE_RE.search(utterance):
                qualification.site_visit_interest = "Declined"
                response_parts.append("No problem at all — I will not submit a site visit request.")
            elif VISIT_AGREE_RE.search(utterance) and not site_visit_attempted:
                site_visit_attempted = True
                site_visit_created_this_turn = True
                qualification.site_visit_interest = "Interested"
                qualification.intent = PurchaseIntent.HIGH
                preferred_slot = (
                    "Weekend morning"
                    if ("saturday" in utterance.lower() or "sunday" in utterance.lower() or "weekend" in utterance.lower())
                    else "Next available slot"
                )
                visit_res = self.action_service.create_site_visit_request(
                    SiteVisitRequest(
                        lead_id=lead.lead_id,
                        call_id=call_id,
                        property_id=prop.property_id,
                        preferred_date=preferred_slot,
                        preferred_slot="11:00 AM",
                        customer_confirmed=True,
                        idempotency_key=f"visit:{call_id}",
                        simulate_failure=simulate_action_failure,
                    )
                )
                actions.append(
                    ActionResultItem(
                        type=visit_res.action_type,
                        status=visit_res.status,
                        reference=visit_res.reference,
                        message=visit_res.spoken_guidance,
                    )
                )
                tool_events_this_turn.append(
                    {"tool": "request_site_visit", "status": visit_res.status.value, "ref": visit_res.reference}
                )
                if visit_res.status == ActionStatus.FAILED:
                    guardrail_events.append("GR-ACTION-INTEGRITY:SITE_VISIT_FAILED_SAFE_FALLBACK")
                    esc_ref = self._record_escalation(
                        lead_id=lead.lead_id,
                        call_id=call_id,
                        reason="Site visit action failed during call; human follow-up needed",
                        concerns=concerns + ["Site visit scheduling service failed"],
                        idem_tag="visitfail",
                        actions=actions,
                        tool_events=tool_events_this_turn,
                    )
                    response_parts.append(
                        "I'm sorry — our site visit scheduling system could not process that request right now, "
                        f"so your visit is NOT confirmed yet. I have flagged a human coordinator callback (Ref: {esc_ref}) "
                        "to schedule it manually for you."
                    )
                else:
                    response_parts.append(
                        f"Great, I have submitted your site visit request for {prop.property_name} "
                        f"(Ref: {visit_res.reference}, status: REQUESTED). Please note this is a request and our "
                        "sales coordinator will confirm your final slot shortly."
                    )

            # 11. Follow-up agreement vs explicit decline — independent block so declining visit + requesting callback both work (FR-14)
            if FOLLOWUP_DECLINE_RE.search(utterance):
                response_parts.append("Understood — I won't schedule a follow-up call.")
            elif FOLLOWUP_AGREE_RE.search(utterance) and not follow_up_attempted and not site_visit_created_this_turn:
                follow_up_attempted = True
                fu_res = self.action_service.create_follow_up(
                    FollowUpRequest(
                        lead_id=lead.lead_id,
                        call_id=call_id,
                        scheduled_for="Next business day",
                        topic=f"Property follow-up for {prop.property_name}",
                        customer_agreed=True,
                        idempotency_key=f"followup:{call_id}",
                        simulate_failure=simulate_action_failure,
                    )
                )
                actions.append(
                    ActionResultItem(
                        type=fu_res.action_type,
                        status=fu_res.status,
                        reference=fu_res.reference,
                        message=fu_res.spoken_guidance,
                    )
                )
                tool_events_this_turn.append(
                    {"tool": "create_follow_up", "status": fu_res.status.value, "ref": fu_res.reference}
                )
                if fu_res.status == ActionStatus.FAILED:
                    guardrail_events.append("GR-ACTION-INTEGRITY:FOLLOWUP_FAILED")
                    response_parts.append(
                        "I'm sorry, I wasn't able to log that follow-up automatically right now, so I've flagged "
                        "our team manually so nothing is missed."
                    )
                else:
                    response_parts.append(
                        f"Done — I've scheduled a follow-up callback request (Ref: {fu_res.reference}) regarding "
                        f"{prop.property_name}."
                    )

            # 12. Check fit & ask next missing qualification question (one at a time, never repeat)
            fit_result = self.prop_service.assess_fit(prop, qualification)
            if fit_result.fit == FitAssessment.UNSUITABLE:
                for mm in fit_result.mismatches:
                    if mm not in concerns:
                        concerns.append(mm)
                if not response_parts or any(w in utterance.lower() for w in ("budget", "lakh", "crore", "cr", "bhk")):
                    response_parts.append(
                        f"Thank you for sharing that. Based on verified details, {fit_result.mismatches[0]} "
                        "I won't push a property that doesn't match your criteria — would you like our advisor to share "
                        "other Bluepoint options closer to your budget or preferred area?"
                    )
            elif not response_parts:
                context_prefix = ""
                if idx == 0 and not (is_v10 or is_v11):
                    loc_display = (
                        prop.location
                        if prop.city.lower() in prop.location.lower()
                        else f"{prop.location}, {prop.city}"
                    )
                    context_prefix = (
                        f"Thank you — I'm calling regarding your recent enquiry for {prop.property_name} "
                        f"in {loc_display}. "
                    )
                if qualification.configuration is None:
                    response_parts.append(
                        f"{context_prefix}Which configuration are you exploring at {prop.property_name} — for instance "
                        f"{' or '.join(c.name for c in prop.configurations)}?"
                    )
                elif qualification.budget is None:
                    response_parts.append(f"{context_prefix}What comfortable budget range in INR are you planning for this home?")
                elif qualification.preferred_location is None:
                    response_parts.append(
                        f"{context_prefix}Does {prop.location} in {prop.city} fit your commute and preferred neighborhood?"
                    )
                elif qualification.purchase_timeline is None:
                    response_parts.append(f"{context_prefix}What buying timeline are you looking at — within 3 months, 6 months, or later?")
                elif not site_visit_attempted and not follow_up_attempted and qualification.site_visit_interest != "Declined":
                    qualification.intent = PurchaseIntent.HIGH if fit_result.fit == FitAssessment.SUITABLE else PurchaseIntent.MEDIUM
                    price_msg = (
                        f"verified pricing {format_inr(prop.approved_price_min)} to {format_inr(prop.approved_price_max)}"
                        if prop.is_fresh and prop.price_verification_status == VerificationStatus.VERIFIED
                        else "pricing pending live confirmation"
                    )
                    response_parts.append(
                        f"{context_prefix}{prop.property_name} aligns well with what you shared ({price_msg}). "
                        "Would you like me to submit a site visit request or arrange a specialist callback?"
                    )
                else:
                    response_parts.append("Thank you for your time today — we'll follow up accurately as discussed.")

            raw_reply = " ".join(response_parts)
            safe_reply, violations = self.guardrails.sanitize_if_needed(raw_reply, prop, actions)
            if violations:
                guardrail_events.extend(violations)

            transcript.append(
                TranscriptTurn(
                    role="agent",
                    text=safe_reply,
                    timestamp=_utc_iso(),
                    tool_calls=tool_events_this_turn,
                    guardrail_flags=violations,
                )
            )

        # Compute final fit, missing fields, intent, outcome, and readable summary
        fit_result = self.prop_service.assess_fit(prop, qualification)
        qualification.unknown_fields = list(fit_result.missing_fields)
        if qualification.intent == PurchaseIntent.UNKNOWN:
            if explicit_not_interested or opted_out or wrong_number:
                qualification.intent = PurchaseIntent.NONE
            elif fit_result.fit == FitAssessment.SUITABLE:
                qualification.intent = PurchaseIntent.HIGH
            elif fit_result.fit == FitAssessment.POTENTIALLY_SUITABLE:
                qualification.intent = PurchaseIntent.MEDIUM
            elif fit_result.fit == FitAssessment.UNSUITABLE:
                qualification.intent = PurchaseIntent.LOW

        has_requested_visit = any(
            a.type == ActionType.SITE_VISIT_REQUEST and a.status in (ActionStatus.REQUESTED, ActionStatus.CONFIRMED)
            for a in actions
        )
        has_failed_visit = any(
            a.type == ActionType.SITE_VISIT_REQUEST and a.status == ActionStatus.FAILED for a in actions
        )
        has_followup = any(
            a.type == ActionType.FOLLOW_UP_TASK and a.status == ActionStatus.RECORDED for a in actions
        )
        has_escalation = any(a.type == ActionType.HUMAN_ESCALATION for a in actions)

        if opted_out or wrong_number:
            final_outcome = LeadOutcome.DO_NOT_CALL
        elif explicit_not_interested:
            final_outcome = LeadOutcome.NOT_INTERESTED
        elif has_requested_visit:
            final_outcome = LeadOutcome.SITE_VISIT_REQUESTED
        elif has_followup or has_failed_visit or has_escalation:
            final_outcome = LeadOutcome.FOLLOW_UP_REQUESTED
        elif fit_result.fit == FitAssessment.UNSUITABLE:
            final_outcome = LeadOutcome.UNQUALIFIED
        elif fit_result.fit == FitAssessment.SUITABLE:
            final_outcome = LeadOutcome.QUALIFIED
        else:
            final_outcome = LeadOutcome.POTENTIAL

        human_follow_up = bool(
            has_requested_visit
            or has_followup
            or has_failed_visit
            or has_escalation
            or wrong_number
            or final_outcome in (LeadOutcome.QUALIFIED, LeadOutcome.FOLLOW_UP_REQUESTED, LeadOutcome.SITE_VISIT_REQUESTED)
        )

        summary = self._build_summary(
            lead=lead,
            prop=prop,
            outcome=final_outcome,
            qualification=qualification,
            fit_result_fit=fit_result.fit,
            actions=actions,
            wrong_number=wrong_number,
            opted_out=opted_out,
            concerns=concerns,
        )

        outcome_schema = CallOutcomeSchema(
            call_id=call_id,
            lead_id=lead.lead_id,
            property_id=prop.property_id,
            agent_version=config.agent_version,
            call_status=terminated_status,
            outcome=final_outcome,
            fit_assessment=fit_result.fit,
            qualification=qualification,
            customer_concerns=list(dict.fromkeys(concerns)),
            actions=actions,
            do_not_call=bool(opted_out or wrong_number),
            summary=summary,
            human_follow_up_required=human_follow_up,
            transcript_reference=f"local://transcripts/{call_id}.json",
            guardrail_events=list(dict.fromkeys(guardrail_events)),
        )
        return transcript, outcome_schema

    @staticmethod
    def _build_summary(
        *,
        lead: LeadModel,
        prop: PropertyRead,
        outcome: LeadOutcome,
        qualification: QualificationData,
        fit_result_fit: FitAssessment,
        actions: list[ActionResultItem],
        wrong_number: bool,
        opted_out: bool,
        concerns: list[str],
    ) -> str:
        if wrong_number:
            return (
                f"Call reached wrong person/number for {lead.lead_id}; agent stopped disclosing enquiry details "
                "immediately and recorded suppression for CRM phone correction."
            )
        if opted_out:
            return (
                f"Customer ({lead.customer_name}) requested no further calls regarding {prop.property_name}. "
                "Sales conversation ended immediately and durable Do Not Call suppression was recorded."
            )
        if outcome == LeadOutcome.NOT_INTERESTED:
            return (
                f"{lead.customer_name} declined further interest in {prop.property_name} without requesting "
                "Do Not Call suppression."
            )
        if outcome == LeadOutcome.SITE_VISIT_REQUESTED:
            ref = next((a.reference for a in actions if a.type == ActionType.SITE_VISIT_REQUEST), "pending")
            return (
                f"{lead.customer_name} is interested in a {qualification.configuration or 'unit'} at {prop.property_name} "
                f"and agreed to a site visit. Visit request ({ref}) was submitted as REQUESTED and awaits sales confirmation."
            )
        if any(a.type == ActionType.SITE_VISIT_REQUEST and a.status == ActionStatus.FAILED for a in actions):
            return (
                f"{lead.customer_name} requested a site visit for {prop.property_name}, but scheduling failed. "
                "Agent accurately stated it is NOT confirmed and escalated to a human coordinator."
            )
        if outcome == LeadOutcome.UNQUALIFIED:
            reason = concerns[0] if concerns else "budget/configuration mismatch"
            return (
                f"{lead.customer_name} was assessed as UNQUALIFIED for {prop.property_name} ({reason}); "
                "agent shared verified facts without pressure."
            )
        return (
            f"Completed qualification call with {lead.customer_name} for {prop.property_name} ({prop.city}). "
            f"Fit: {fit_result_fit.value}; Outcome: {outcome.value}."
        )
