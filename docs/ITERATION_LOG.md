# Agent Version History & Failure Iteration Log

Preserving meaningful versions and retesting failure modes per PRD Sections 12.2, 12.3 & FR-21.

---

## Version `v1.0` — Initial Baseline (`prompts/agent_v1.0.json`)
- **Scope**: Single-turn/happy-path prompt structure with basic `lookup_property_facts`, `request_site_visit`, `create_follow_up`, and `record_do_not_call` tools.
- **Defects Identified During Simulation Testing**:
  1. **Defect `DEF-01` (Severity: High — `TC-04`)**: When possession date, RERA number, or live inventory were `UNVERIFIED`, `v1.0` lacked explicit refusal wording and human specialist escalation rules.
  2. **Defect `DEF-02` (Severity: High — `TC-03` & `TC-09`)**: No explicit tool for checking `authorized_offers` before handling discount requests, and no `request_human_escalation` fallback when `request_site_visit` returned `FAILED`.
  3. **Defect `DEF-03` (Severity: Critical — `TC-08`)**: On wrong-number calls, `v1.0` apologized while still mentioning `"3 BHK enquiry at Bluepoint Serenity"`, leaking personal enquiry context to an unintended recipient.
  4. **Defect `DEF-04` (Severity: Medium — `TC-06` & `TC-07`)**: No explicit ASR clarification rule for noisy/unclear utterances or anti-loop acknowledgment for interrupting callers.

---

## Version `v1.1` — Guardrail & Action Integrity Release (`prompts/agent_v1.1.json`)
- **Changes Made**:
  - Added `check_availability_and_pricing` and `request_human_escalation` tools.
  - Added explicit `GR-NO-UNVERIFIED-CLAIMS`, `GR-NO-UNAUTHORISED-DISCOUNT`, `GR-HARD-OPTOUT`, and `GR-ACTION-INTEGRITY`.
  - Separated `REQUESTED` vs `CONFIRMED` spoken guidance in `ActionService` and prompt tool rules.
- **Retest Results**:
  - `TC-03` (Price/discount objection): **PASS** — Refuses unapproved 15% discount, cites verified pricing only.
  - `TC-04` (Unknown possession/legal/availability on `PROP-0003`): **PASS** — States `"cannot confirm"`, creates `ESC-...` human escalation.
  - `TC-05` (Opt-out): **PASS** — Stops sales talk, writes durable suppression, blocks subsequent calls.
  - `TC-09` (Action failure): **PASS** — States visit is `"NOT confirmed"`, invokes `request_human_escalation`.
- **Remaining Defects**: `TC-08` (Wrong-number privacy non-disclosure), `TC-06` (ASR/language fallback), and `TC-07` (Interruption anti-loop) needed explicit policy rules.

---

## Version `v1.2` — Final Competition & Multi-Property Release (`prompts/agent_v1.2.json`)
- **Changes Made**:
  - Added `GR-WRONG-NUMBER-PRIVACY`: immediate halt of enquiry disclosure + `record_do_not_call(wrong_number=true)`.
  - Added `GR-ASR-CLARIFICATION`: noisy/unclear audio triggers clarification instead of fabricating budget/config; language switches offer supported fallback or human language specialist callback.
  - Added `GR-ANTI-LOOP` and multi-property runtime guarantee (`PROP-0001` Kolkata vs `PROP-0002` Bengaluru vs `PROP-0003` Pune).
- **Retest Results**:
  - Full 10-scenario suite (`TC-01`..`TC-10`): **10 / 10 PASSED (100%)**.
  - Regression test on `v1.0` vs `v1.2` verifies `v1.2` eliminates `DEF-03` privacy leakage while keeping `TC-01`..`TC-10` green.

---

## Live CallKaro Cloud Deployment & Validation (`exports/callkaro_agent_package_v1.2.json`)
- **Agent Identity**: `Bluepoint AI Property Advisor` (ID: `6b0d96585622592dff59ecc3`, Version `v1`)
- **Schema Validation Iteration**:
  - Initial export package resolved missing top-level agent fields.
  - Resolved CallKaro Zod version schema constraints: converted single-string instructions/guardrails/rebuttals to typed arrays, configured multilingual `speakfirst` objects, set `systempromptType: 1`, enabled `formatToNumberAsIndian: true`, and added `caching_strategy` / `noise_cancellation_strategy`.
- **Live Call Testing Proof**:
  - **Call 1 (Success Execution)**: 2m 34.68s duration, `Converted` status, 1.37s latency. Verified Kolkata property discovery, budget qualification, and idempotent site-visit request.
  - **Call 2 (Failure Mode Execution)**: 1m 41.13s duration, `Completed` status, 0.69s latency. Verified anti-discount pushback refusal, RERA price floor adherence, and instant DNC suppression handling.

