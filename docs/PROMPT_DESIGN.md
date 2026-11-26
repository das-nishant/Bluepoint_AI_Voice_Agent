# Prompt Design & Runtime Guardrails

Bluepoint AI strictly separates **agent instructions/persona** (`prompts/agent_v*.json`) from **runtime property and lead records** (`data/properties.json` / database) and **code-enforced guardrails** (`backend/src/bluepoint/agent/guardrails.py` and `backend/src/bluepoint/services/`).

## 1. Eight-Part Prompt Architecture (`AgentPromptSections`)

Every agent version defines eight clean sections rendered dynamically at call time via `render_system_prompt`:

1. **Identity & Disclosure**: Explicitly identifies the caller as *Bluepoint AI*, an automated voice assistant calling on behalf of *Bluepoint Homes*, confirms it is speaking with `{{customer_name}}` and whether it is a convenient moment **before** disclosing `{{enquiry_source}}` and `{{property_name}}` (privacy protection on wrong-number calls).
2. **Objective**: Capture buyer needs, verify fit against `{{property_id}}`, answer questions truthfully, and initiate only customer-agreed actions.
3. **Runtime Context**: Injects all 17 verified runtime variables (`{{lead_id}}`, `{{property_id}}`, `{{approved_price_range_display}}`, `{{possession_summary}}`, `{{legal_summary}}`, `{{authorized_offers_summary}}`, `{{last_verified_at}}`, etc.). Zero property facts are hardcoded.
4. **Conversation Strategy**: Six-stage progressive flow (Disclosure & confirmation -> Enquiry confirmation -> Adaptive single-question discovery -> Fit explanation -> Objection handling -> Next step & status readback).
5. **Qualification Rules**: Enforces explicit INR numeric ranges (`budget_min`, `budget_max`), logs missing fields in `unknown_fields`, and forbids guessing when ASR audio is noisy.
6. **Guardrails**: Prohibits fabricated pricing, unauthorized discounts, unverified possession/RERA assurances, false scarcity/urgency, wrong-number context disclosure, and continued pitching after opt-out.
7. **Tool-Use Rules**: Requires calling `lookup_property_facts` / `check_availability_and_pricing` before claims, checking explicit agreement before `request_site_visit` / `create_follow_up`, separating `REQUESTED` vs `CONFIRMED`, and escalating on `FAILED`.
8. **Output Contract**: Enforces PRD Appendix A `CallOutcomeSchema`, keeping `NOT_INTERESTED` strictly separate from `DO_NOT_CALL`, and `NO_ANSWER` separate from rejection.

## 2. Defense-in-Depth Guardrails (Code + Prompt)

Prompt instructions alone are never trusted for compliance:
- **Pre-Call Eligibility Gate (`EligibilityService`)**: Executes before any outbound call and writes a `ConsentAuditModel` row. Blocks `do_not_call=True`, active phone numbers in `suppressions`, missing/non-`GRANTED` permission, missing `permission_source`/`permission_timestamp`, archived properties, or invalid E.164 numbers.
- **Durable Opt-Out Outside the LLM (`ActionService.record_do_not_call`)**: Updates `LeadModel.do_not_call=True`, `contact_permission_status="REVOKED"`, `lead_status="DO_NOT_CALL"`, and inserts an active phone-level `SuppressionEntryModel`.
- **Utterance Audit (`GuardrailEngine`)**: Scans agent utterances for false urgency patterns, unverified possession/RERA claims, and premature `"visit is confirmed"` phrasing when the tool status is `REQUESTED` or `FAILED`.
