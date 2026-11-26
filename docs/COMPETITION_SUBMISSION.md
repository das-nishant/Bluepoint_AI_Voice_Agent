# CallKaro Competition Integration & Submission Guide ("The Golden Hour")

Aligned with **CallKaro × E-Cell, IIT Kharagpur — The Golden Hour** (Submission Kit, CLI Cheat Sheet, and Evaluation Rubric).

---

## 1. Evaluation Rubric Alignment (100%)

| Criterion | Weight | How This Repository Addresses It |
| --- | --- | --- |
| **Architecture & prompt engineering** | 25% | 8-section prompt ([PROMPT_DESIGN.md](PROMPT_DESIGN.md)), hard pre-call gate, code-enforced [GuardrailEngine](../backend/src/bluepoint/agent/guardrails.py), stall/pushback/ASR/wrong-number handling. |
| **Data & variable design** | 20% | Zero property hardcoding; 17 runtime variables across 3 distinct properties (`PROP-0001` Kolkata, `PROP-0002` Bengaluru, `PROP-0003` Pune unverified). |
| **Actions & outcomes** | 20% | Idempotent actions (`site_visit_request`, `follow_up_task`, `do_not_call`, `human_escalation`), `REQUESTED` != `CONFIRMED`, Appendix A structured outcomes. |
| **Testing rigour** | 15% | 10-scenario suite (`TC-01`..`TC-10`), 28 automated unit/API tests, preserved `v1.0` -> `v1.1` -> `v1.2` iteration history ([ITERATION_LOG.md](ITERATION_LOG.md)). |
| **Call quality** | 20% | Judged from your two live CallKaro call recordings. |

---

## 2. Official CallKaro `ck` CLI Submission Workflow

Once you install and log into the CallKaro CLI (`ck`) and configure your agent using [callkaro_agent_package_v1.2.json](../exports/callkaro_agent_package_v1.2.json):

### Step 1 — Verify Login
```bash
ck whoami
```

### Step 2 — Run Test Calls (ALWAYS `--test`, never dial a real unverified customer number)
**Test Call 1 — Property A (`PROP-0001`, Bluepoint Serenity, Kolkata):**
```bash
ck calls make --agent <agentId> --to <your-verified-number> --test --versions <versionId> \
  --var lead_id="LEAD-0001" \
  --var customer_name="Ananya Chatterjee" \
  --var preferred_language="en" \
  --var enquiry_source="Website Enquiry Form" \
  --var property_id="PROP-0001" \
  --var property_name="Bluepoint Serenity" \
  --var city="Kolkata" \
  --var location="Action Area II, New Town, Kolkata" \
  --var property_type="Residential Apartment" \
  --var approved_price_range_display="INR 62.0 lakh to INR 85.0 lakh" \
  --var configurations_summary="2 BHK (920 sq.ft, INR 62.0 lakh-INR 71.0 lakh); 3 BHK (1245 sq.ft, INR 74.0 lakh-INR 85.0 lakh)" \
  --var amenities_summary="Clubhouse with indoor gym, Landscaped podium garden, EV charging bays, 24x7 gated security" \
  --var possession_summary="VERIFIED: December 2027 (verified target handover)" \
  --var availability_summary="AVAILABLE (2 BHK and 3 BHK inventory open)" \
  --var legal_summary="VERIFIED: WBRERA/P/KOL/2025/001420" \
  --var authorized_offers_summary="[OFFER-SERENITY-ZERO-FLOOR-RISE] Zero Floor-Rise Waiver (Floors 1 to 5)" \
  --var last_verified_at="2026-11-20T10:00:00+00:00"
```

**Test Call 2 — Property B (`PROP-0002`, Bluepoint Horizon, Bengaluru) using the EXACT SAME `<agentId>` and `<versionId>`:**
```bash
ck calls make --agent <agentId> --to <your-verified-number> --test --versions <versionId> \
  --var lead_id="LEAD-0003" \
  --var customer_name="Siddharth Nair" \
  --var preferred_language="en" \
  --var enquiry_source="WhatsApp Campaign" \
  --var property_id="PROP-0002" \
  --var property_name="Bluepoint Horizon" \
  --var city="Bengaluru" \
  --var location="Whitefield Main Road, Bengaluru" \
  --var property_type="Sky Villas & Row Houses" \
  --var approved_price_range_display="INR 1.45 Cr to INR 2.20 Cr" \
  --var configurations_summary="3 BHK (1680 sq.ft, INR 1.45 Cr-INR 1.75 Cr); 4 BHK (2320 sq.ft, INR 1.88 Cr-INR 2.20 Cr)" \
  --var amenities_summary="Private terrace decks, Temperature-controlled lap pool, Co-working business lounge, Solar microgrid backup" \
  --var possession_summary="VERIFIED: June 2028 (verified Phase 1 handover)" \
  --var availability_summary="AVAILABLE (3 BHK Sky Villas and 4 BHK Row Houses available)" \
  --var legal_summary="VERIFIED: PRM/KA/RERA/1251/446/PR/202511/007812" \
  --var authorized_offers_summary="NONE — No cash discounts or waivers are authorized." \
  --var last_verified_at="2026-11-22T09:30:00+00:00"
```

### Step 3 — Fetch Recording Links (`recording.recordingUrl`)
```bash
ck calls get <callId> --json
```

### Step 4 — Export Final Submission Agent JSON
```bash
ck agents export <agentId> --versions <versionId> --file submission.json
```

---

## 3. Webhook & Mid-Call Tool Wiring (Optional Live Backend)

If you expose this FastAPI backend over HTTPS:
- Set CallKaro's `call_ended` webhook to `https://<your-domain>/api/v1/webhooks/callkaro`
- Point CallKaro custom functions to `https://<your-domain>/api/v1/tools/callkaro/{tool_name}` (listed in [callkaro_agent_package_v1.2.json](../exports/callkaro_agent_package_v1.2.json))
- Set `CALLKARO_API_KEY`, `CALLKARO_AGENT_ID`, and `CALLKARO_WEBHOOK_SECRET` in `.env` and switch `VOICE_PROVIDER=callkaro`
