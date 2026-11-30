# Bluepoint AI — Autonomous Real Estate Voice Agent

> **CallKaro × E-Cell, IIT Kharagpur — "The Golden Hour" Voice AI Hackathon**  
> Autonomous first-contact lead qualification system built with a symmetric **`backend/` + `frontend/`** architecture, strict RERA/pricing guardrails, dynamic multi-city inventory matching, zero property hardcoding, idempotent business actions, CallKaro AI cloud integration, and a 10-scenario behavioral qualification benchmark.

---

## 🏆 Final Competition Deliverables & Live Status

| Deliverable | File / Reference | Details & Verification |
| :--- | :--- | :--- |
| **1. Exported Agent Configuration** | [`exports/callkaro_agent_package_v1.2.json`](exports/callkaro_agent_package_v1.2.json)<br>[`exports/bluepoint_agent_v1.2.json`](exports/bluepoint_agent_v1.2.json) | **100% Validated** — CallKaro-native 46+ attribute schema (Zod validated, 0 missing fields). Full prompt instructions, tools, dynamic variables, and guardrails. |
| **2. Live Agent ID (CallKaro)** | Agent ID: `6b0d96585622592dff59ecc3`<br>Version: `v1` (Published) | Live on CallKaro AI platform with Deepgram Nova-2 transcriber and ElevenLabs natural voice pipeline. |
| **3. Call Recording 1 (Success Mode)** | [`recordings/call_1_successful_qualification.mp3`](recordings/) | **Duration: 2m 34.68s** · Status: `Converted` · Latency: 1.37s · Successful Kolkata 3 BHK qualification, budget check (₹78.5L), and scheduled site visit request. |
| **4. Call Recording 2 (Failure Mode)** | [`recordings/call_2_failure_mode_guardrail.mp3`](recordings/) | **Duration: 1m 41.13s** · Status: `Completed` · Latency: 0.69s · Bengaluru price discount pushback, zero-discount guardrail enforcement, and DNC opt-out handling. |
| **5. Testing & Verification Suite** | `python -m unittest discover -s backend/tests -v` | **28/28 Unit & Integration Tests Passing** (RERA gates, idempotency, property switching, CallKaro adapter, and Appendix A contracts). |
| **6. Full-Screen Dashboard** | `frontend/dist/` (Served via FastAPI `:8000`) | Modern minimalist SaaS interface ("Nido Scout" aesthetic: edge-to-edge layout, responsive sidebar dock, and live qualification suite). |

---

## 📐 Scoring Criteria Alignment (100%)

1. **Architecture & Prompt Engineering (25%)**:
   - 8-part modular system prompt with dynamic variable injection (`{{customer_name}}`, `{{property_name}}`, `{{approved_price_range_display}}`).
   - Strict one-question-at-a-time discovery and 1–3 sentence conversational brevity cap.
   - Dual-layer guardrails: prompt-level instructions + code-enforced [`GuardrailEngine`](backend/src/bluepoint/agent/guardrails.py).

2. **Data Schema & Variable Design (20%)**:
   - Zero property facts or prices hardcoded in prompts.
   - 17 runtime variables dynamically populated from authoritative inventory across 3 real cities:
     - Kolkata (`PROP-0001` - The Grand Orchard, ₹78.5L)
     - Bengaluru (`PROP-0002` - Skyline Serenity, ₹74.5L)
     - Pune (`PROP-0003` - Horizon Bay, unverified RERA/possession testing)

3. **Actions, Tool Calling & Intent Resolution (20%)**:
   - Authoritative mid-call tool execution (`lookup_property_facts`, `check_availability_and_pricing`, `record_customer_consent`, `schedule_site_visit_request`, `register_lead_opt_out`).
   - Strict distinction: site visits are marked `REQUESTED`, never `CONFIRMED`.
   - Appendix A structured call outcome JSON generated for CRM handoff.

4. **Testing Rigour & Edge-Case Handling (15%)**:
   - 10 automated test scenarios (`TC-01` to `TC-10`) covering wrong numbers, aggressive discount demands, unverified RERA facts, noisy audio, interruptions, and tool failures.
   - Preserved version progression (`v1.0` -> `v1.1` -> `v1.2`) with documented defect resolution in [`docs/ITERATION_LOG.md`](docs/ITERATION_LOG.md).

5. **Call Quality, Latency & Naturalness (20%)**:
   - Proven on CallKaro AI cloud with sub-second response latency (0.69s to 1.37s).
   - High conversational naturalness via Deepgram Nova-2 speech-to-text and ElevenLabs voice synthesis.

---

## 🗂️ Project Layout

```text
Bluepoint_AI_Voice_Agent/
├── backend/                   # FastAPI server, domain services, CallKaro adapter, tests
│   ├── pyproject.toml
│   ├── requirements.txt
│   ├── src/bluepoint/
│   │   ├── adapters/          # VoiceProviderAdapter, CallKaroAdapter, LocalSimAdapter
│   │   ├── agent/             # nlu.py, prompt_renderer.py, guardrails.py, runtime.py
│   │   ├── api/               # REST API + CallKaro webhook & mid-call tool routes
│   │   ├── db/                # SQLAlchemy 2.0 ORM models & seed loader
│   │   ├── schemas/           # Vendor-neutral Pydantic data contracts (Appendix A)
│   │   ├── services/          # Eligibility gate, property fit, idempotent actions, registry
│   │   └── simulation/        # Executable TC-01..TC-10 scenario runner
│   └── tests/                 # 28 unit & API integration tests
├── frontend/                  # Vite + React + TypeScript Ops & QA Console
│   ├── src/                   # Components, API clients, styles.css
│   └── dist/                  # Production bundle built and served by FastAPI
├── data/                      # Approved multi-city property datasets & sample leads
├── prompts/                   # Preserved agent versions (v1.0 -> v1.1 -> v1.2)
├── exports/                   # CallKaro native package & bluepoint agent JSONs
├── recordings/                # Two complete audio call recordings (.mp3/.wav)
├── docs/                      # Architecture, prompt design, iteration log, submission guide
└── scripts/                   # Export, package update, and simulation runner scripts
```

---

## 🚀 Quick Start (`cmd.exe` or PowerShell)

### 1. Start Backend API & Dashboard
```bat
cd /d C:\Users\nisha\Devlopment\Bluepoint_AI_Voice_Agent
python -m uvicorn bluepoint.api.app:app --app-dir backend\src --host 127.0.0.1 --port 8000
```
Open **`http://127.0.0.1:8000/`** to view the full-screen production dashboard.

### 2. Frontend Development Server (Optional Hot-Reload)
```bat
cd /d C:\Users\nisha\Devlopment\Bluepoint_AI_Voice_Agent\frontend
npm install
npm run dev
```
Open **`http://127.0.0.1:5173/`** (proxies `/api` and `/health` to backend on `:8000`).

To rebuild the production UI:
```bat
npm run build
```

### 3. Run Automated Unit & Integration Tests (28 Tests)
```bat
set PYTHONPATH=backend\src
python -m unittest discover -s backend\tests -v
```

### 4. Regenerate Export Packages
```bat
python scripts\update_callkaro_package.py
```

---

## 📚 Documentation & Reference Guides
- [Competition Submission Guide](docs/COMPETITION_SUBMISSION.md)
- [Prompt Design & Guardrails](docs/PROMPT_DESIGN.md)
- [PRD Analysis & Architecture](docs/PRD_ANALYSIS_AND_ARCHITECTURE.md)
- [Version Iteration Log (`v1.0` -> `v1.2`)](docs/ITERATION_LOG.md)
- [CallKaro Agent Configuration Package](exports/callkaro_agent_package_v1.2.json)
- [Bluepoint Agent JSON (`v1.2`)](exports/bluepoint_agent_v1.2.json)
