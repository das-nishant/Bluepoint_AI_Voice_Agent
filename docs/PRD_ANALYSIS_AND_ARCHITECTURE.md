# Bluepoint AI — PRD Analysis, Architecture & Implementation Plan

> Prepared strictly against the Bluepoint AI PRD (v1.0) and verified CallKaro AI developer API/webhook capabilities.

---

## 1. Concise Understanding of the Product

**Bluepoint AI** is an autonomous real-estate outbound voice qualification system built for **Bluepoint Homes** to eliminate the "Golden Hour" lead-response delay. Instead of allowing enquiries from portals, websites, WhatsApp, and ads to sit uncontacted for hours, the system:

1. Validates documented contact permission, suppression/Do-Not-Call (DNC) lists, and calling eligibility **before** any call is attempted.
2. Dynamically loads the lead context and **approved, timestamped property data** using the lead's `property_id` (never hardcoding one property into the prompt).
3. Conducts a natural, empathetic, single-question-at-a-time voice call that:
   - Identifies itself as an AI assistant for Bluepoint Homes and checks availability to talk.
   - Captures structured qualification fields (`budget_min`, `budget_max`, `preferred_configuration`, `preferred_location`, `purchase_timeline`, `purchase_intent`, optional `financing_preference`, `site_visit_interest`, `decision_context`).
   - Compares buyer needs against verified property facts (`SUITABLE`, `POTENTIALLY_SUITABLE`, `UNSUITABLE`, `UNKNOWN`).
   - Answers questions and handles objections strictly from verified data or live tool results (never inventing prices, discounts, possession dates, legal/RERA status, or false urgency).
   - Executes real, idempotent business actions (`site_visit_request`, `follow_up_task`, `do_not_call`, `human_escalation`) and speaks **only** the verified tool result (`REQUESTED` ≠ `CONFIRMED`).
   - Terminates persuasion immediately on opt-out and records a durable suppression event.
4. Produces an auditable, human-readable structured call outcome (`CallOutcome`, matching Appendix A) plus full consent, action, and guardrail audit trails for human sales executives and compliance reviewers.

---

## 2. Component-Level Architecture

```
+-----------------------+       +------------------------------------------+
|  Lead / Enquiry Input | ----> |          FastAPI Backend (Core)          |
|  (Webhooks / CSV/UI)  |       |                                          |
+-----------------------+       |  1. Eligibility & Consent Gate           |
                                |  2. Property Resolution & Freshness      |
+-----------------------+       |  3. Idempotent Action Services           |
|  Approved Property    | ----> |     - site_visit_request (REQUESTED)     |
|  Catalog (JSON / DB)  |       |     - follow_up_task                     |
+-----------------------+       |     - do_not_call (hard suppression)     |
                                |     - human_escalation                   |
                                |  4. Call Outcome & Audit Persistence     |
                                +-----+------------------------------+-----+
                                      |                              ^
                  VoiceProviderAdapter|                              | Mid-call Tools &
                 (Vendor-neutral ABC) |                              | Post-call Webhooks
                                      v                              |
                     +----------------+----------------+             |
                     |                                 |             |
           +---------+----------+            +---------+----------+  |
           | CallKaroAdapter    |            | LocalSimAdapter    |--+
           | POST /call/outbound|            | Deterministic +    |
           | metadata={{vars}}  |            | Optional LLM Mode  |
           +---------+----------+            +--------------------+
                     |
                     v
           +--------------------+
           | CallKaro AI Cloud  |
           | Telephony, STT/TTS |
           | Dialogue, Recording|
           +--------------------+
```

### Key Architectural Boundaries
- **Vendor-Neutral Domain Core (`backend/src/bluepoint/schemas`, `services`, `db`)**: Contains all business logic, qualification rules, DNC enforcement, property fit scoring, idempotency, and audit records with zero CallKaro imports.
- **Adapter Layer (`backend/src/bluepoint/adapters`)**: Defines `VoiceProviderAdapter` so `CallKaroAdapter` and `LocalSimAdapter` are completely swappable.
- **Prompt & Guardrail Separation (`prompts/`, `backend/src/bluepoint/agent`)**: Versioned agent JSON configs (`v1.0`, `v1.1`, `v1.2`) store persona, stage policy, tool contracts, and prompt templates separately from runtime property/lead records.
- **Ops & QA Console (`frontend/`)**: Vite + React + TypeScript web UI (built into `frontend/dist/` and served by FastAPI) to inspect properties, leads, eligibility blocks, run the 10-scenario suite (`TC-01`..`TC-10`), inspect call transcripts/outcomes, browse OpenAPI docs, and download exported agent JSONs.

---

## 3. Platform-Native vs. Backend / External Integration Split

Based on CallKaro AI's published developer API & webhook capabilities (`api.callkaro.ai` / `docs.callkaro.ai`):

| Capability | CallKaro Platform-Native | External Backend (`bluepoint` FastAPI) | Notes / Fallback |
| --- | --- | --- | --- |
| Telephony, SIP/PSTN dialing, STT/TTS, audio recording | **Yes** | No | Handled by CallKaro during live calls (`recordingUrl` returned on `call_ended`). |
| Outbound call initiation | **Yes** (`POST https://api.callkaro.ai/call/outbound`) | Calls adapter after passing hard eligibility gate | Requires `X-API-KEY`, `agent_id`, `to_number` (E.164), `metadata`. |
| Runtime context injection | **Yes** (`metadata` -> `{{var_name}}` prompt placeholders) | Assembles & validates property + lead variables first | Never pass raw secrets in `metadata`. |
| Pre-call consent / DNC / suppression gate | Not relied upon as sole control | **Yes (Authoritative)** | Hard Python gate + DB suppression table before calling CallKaro API. |
| Authoritative property catalog & freshness checks | Static KB is insufficient for dynamic pricing/freshness | **Yes** (DB + `lookup_property_facts` / `check_availability_and_pricing`) | Mid-call HTTP tool called by CallKaro custom function or LocalSim. |
| Site-visit request (`REQUESTED` vs `CONFIRMED`), follow-up, idempotency | Custom function invocation only | **Yes** (`POST /api/v1/actions/*` & `/api/v1/tools/callkaro/*`) | Enforces `Idempotency-Key` and prevents false confirmation. |
| Hard opt-out / suppression persistence | LLM can end call, but durable suppression needs backend | **Yes** (`record_do_not_call`) | Writes both `Lead.do_not_call=True` and phone-level `SuppressionEntry`. |
| Post-call outcome extraction & transcript delivery | **Yes** (`call_ended` webhook with `transcription`, `post_call`, `post_call_detail`, `functions_called`) | **Yes** (`POST /api/v1/webhooks/callkaro`) | Maps CallKaro `call_ended` envelope to Appendix A `CallOutcomeSchema`. |
| Automated 10-scenario simulation & regression testing | Manual/platform test calls in CallKaro UI | **Yes** (`backend/src/bluepoint/simulation/`) | Deterministic simulator + real backend DB/actions + version iteration log. |
| Dashboard "Export Agent JSON" competition file | CallKaro UI exports its proprietary workspace JSON | **Yes** (Vendor-neutral JSON + CallKaro Package JSON) | CallKaro's internal dashboard export format is not publicly documented in `docs.callkaro.ai`; we export a full vendor-neutral JSON AND a CallKaro configuration package ready for import/entry into CallKaro UI. |

---

## 4. Proposed Data Models & API Contracts

### Core Data Models (SQLAlchemy + Pydantic v2)
- **`PropertyRecord`**: `property_id`, `property_name`, `city`, `location`, `property_type`, `configurations` (JSON), `approved_price_min`, `approved_price_max`, `currency` (`INR`), `price_unit`, `amenities` (JSON), `possession_status`, `possession_date`, `possession_verification_status` (`VERIFIED|UNVERIFIED|UNAVAILABLE|UNKNOWN`), `availability_status`, `availability_units_note`, `legal_registration_facts`, `legal_verification_status`, `authorized_discounts` (JSON), `source_reference`, `last_verified_at`, `data_status` (`ACTIVE|STALE|ARCHIVED`).
- **`LeadRecord`**: `lead_id`, `customer_name`, `phone` (E.164), `property_id`, `preferred_language`, `enquiry_source`, `enquiry_timestamp`, `contact_permission_status` (`GRANTED|PENDING|DENIED|REVOKED`), `permission_source`, `permission_timestamp`, `do_not_call`, `wrong_number_flagged`, `budget_min`, `budget_max`, `budget_currency`, `preferred_configuration`, `preferred_location`, `purchase_timeline`, `purchase_intent`, `financing_preference`, `site_visit_interest`, `decision_context`, `lead_status`.
- **`SuppressionEntry`**: `id`, `phone`, `lead_id`, `reason` (`OPT_OUT|WRONG_NUMBER|ADMIN_BLOCK`), `source`, `call_id`, `created_at`.
- **`CallRecord`**: `call_id`, `lead_id`, `property_id`, `provider`, `provider_call_id`, `agent_version`, `correlation_id`, `started_at`, `ended_at`, `duration_seconds`, `call_status`, `outcome` (8 PRD outcomes), `fit_assessment`, `transcript_reference`, `transcript_json`, `recording_reference`, `summary`, `extracted_qualification`, `customer_concerns`, `action_results`, `guardrail_events`, `human_follow_up_required`, `do_not_call`, `failure_reason`.
- **`ActionAudit`**: `action_id`, `idempotency_key` (unique per action_type), `call_id`, `lead_id`, `action_type`, `request_payload`, `result_status` (`REQUESTED|CONFIRMED|FAILED|RECORDED`), `provider_reference`, `error_details`, `created_at`.
- **`ConsentAudit`**: `event_id`, `lead_id`, `call_id`, `event_type` (`ELIGIBILITY_CHECK|PERMISSION_RECORDED|OPT_OUT|WRONG_NUMBER`), `allowed`, `reason`, `permission_source`, `permission_version`, `channel`, `purpose`, `status`, `created_at`.

### REST API Contracts (`/api/v1`)
- `POST /api/v1/leads`, `GET /api/v1/leads`, `GET /api/v1/leads/{lead_id}`
- `GET /api/v1/properties`, `POST /api/v1/properties`, `GET /api/v1/properties/{property_id}`
- `POST /api/v1/calls`, `GET /api/v1/calls`, `GET /api/v1/calls/{call_id}`, `POST /api/v1/calls/{call_id}/outcome`
- `POST /api/v1/actions/site-visits`, `POST /api/v1/actions/follow-ups`, `POST /api/v1/actions/do-not-call`, `POST /api/v1/actions/human-escalations`
- `POST /api/v1/webhooks/callkaro` (handles `call_ended`), `POST /api/v1/tools/callkaro/{tool_name}` (mid-call custom functions)
- `GET /api/v1/agent/export`, `POST /api/v1/agent/import`, `GET /api/v1/agent/export/callkaro`
- `POST /api/v1/simulations/run`, `GET /api/v1/audit/consent`, `GET /api/v1/audit/actions`, `GET /api/v1/dashboard/summary`

---

## 5. Phased Implementation Plan & Acceptance Criteria

1. **Phase 1 — Architecture & Scaffold**: Repo structure (`backend/` + `frontend/`), `.env.example`, `backend/requirements.txt`, architecture doc. *AC: Clean structure, zero hardcoded secrets.*
2. **Phase 2 — Data Contracts, ORM & Seed Data**: Pydantic v2 schemas, SQLAlchemy 2.0 models (SQLite default / Postgres compatible), 3 materially different Bluepoint properties + sample leads. *AC: Schema unit tests pass, Appendix A outcome contract validates strictly.*
3. **Phase 3 — Core Services**: Pre-call eligibility & suppression gate, property resolution & freshness/fit service, idempotent action services, call lifecycle & outcome builder. *AC: Eligibility blocks DNC & unpermitted leads; idempotency prevents duplicate bookings; `REQUESTED` != `CONFIRMED`.*
4. **Phase 4 — Adapters, Agent Runtime & FastAPI**: `CallKaroAdapter` + `LocalSimAdapter`, prompt renderer, runtime guardrails, tool router, and all REST/webhook endpoints. *AC: Both local simulation and CallKaro payload mapping verified by tests.*
5. **Phase 5 — Simulation Suite, Version History & Ops Console**: `TC-01`..`TC-10` executable scenario suite, `v1.0` -> `v1.1` -> `v1.2` configs + iteration log, exportable JSON artifacts, and FastAPI web console. *AC: 10/10 scenarios pass cleanly; export/import round-trips cleanly.*
6. **Phase 6 — End-to-End Verification**: Full `unittest` suite + simulation suite + live FastAPI smoke test. *AC: All tests and scenarios pass with zero skipped assertions.*

---

## 6. Assumptions, Missing Credentials & Platform Limitations

- **Missing Credentials**: No `CALLKARO_API_KEY`, `CALLKARO_AGENT_ID`, `CALLKARO_WEBHOOK_SECRET`, or external LLM API keys are present in the environment. Therefore:
  - `CallKaroAdapter` implements the verified `https://api.callkaro.ai/call/outbound` and `call_ended` webhook contracts and gracefully rejects live dialing with an explicit configuration error until credentials are set in `.env`.
  - All automated tests and simulation scenarios execute end-to-end against `LocalSimAdapter` (deterministic policy-driven voice simulator running against the real DB and action services; CallKaro handles live telephony/STT/TTS/LLM execution when `VOICE_PROVIDER=callkaro`).
- **Competition Audio Recordings & Live CallKaro Dashboard Export**:
  - Actual PSTN/SIP audio recordings and the CallKaro web dashboard's proprietary export button require a live CallKaro workspace with verified telephony credits and phone numbers.
  - This repository delivers the complete backend, mid-call tool webhooks, post-call webhook receiver, vendor-neutral exported agent JSON, CallKaro-mapped setup package, and full simulated call transcripts + structured outcomes for all 10 scenarios, plus clear instructions in `docs/COMPETITION_SUBMISSION.md` for capturing the two live CallKaro call recordings.
- **Database**: Configured for `sqlite:///./bluepoint.db` by default for immediate zero-dependency execution, using standard SQLAlchemy 2.0 models compatible with `postgresql+psycopg2://...` in production.
- **Compliance**: Pre-call consent checks and DNC suppression are enforced technically; jurisdiction-specific telecom/TRAI/DND/recording-disclosure wording must still undergo legal review prior to live dialing.
