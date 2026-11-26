# Bluepoint AI — Autonomous Real Estate Voice Agent

Platform-independent autonomous real estate voice qualification system built from the **Bluepoint AI PRD (v1.0)** and **The Golden Hour (CallKaro × E-Cell, IIT Kharagpur)** specification, featuring a symmetric **`backend/` + `frontend/`** architecture, hard pre-call consent/DNC compliance, multi-property runtime resolution, idempotent business actions, CallKaro AI adapter, and 10-scenario simulation suite.

---

## Project Layout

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
├── data/                      # Approved multi-city property datasets & sample leads
├── prompts/                   # Preserved agent versions (v1.0 -> v1.1 -> v1.2)
├── exports/                   # Exported agent JSON, CallKaro setup package & test report
├── docs/                      # Architecture, prompt design, iteration log, submission guide
└── scripts/                   # Export & simulation report generator
```

---

## Quick Start (`cmd.exe`)

### 1. Start Backend API (Terminal 1)
```bat
cd /d C:\Users\nisha\Devlopment\Bluepoint_AI_Voice_Agent
python -m uvicorn bluepoint.api.app:app --app-dir backend\src --host 127.0.0.1 --port 8000
```
*(Or run `scripts\start_backend.bat`)*

### 2. Frontend (`frontend/` — Vite + React + TypeScript, Terminal 2)
**Vite Hot-Reload Dev Server** (in a second `cmd` window; proxies `/api` & `/health` to `:8000`):
```bat
cd /d C:\Users\nisha\Devlopment\Bluepoint_AI_Voice_Agent\frontend
npm install
npm run dev
```
*(Or run `scripts\start_frontend.bat`)*

**Production Bundle** (served directly by FastAPI at `http://127.0.0.1:8000/`):
```bat
cd /d C:\Users\nisha\Devlopment\Bluepoint_AI_Voice_Agent\frontend
npm run build
```

Open:
- **Vite Dev UI**: `http://127.0.0.1:5173/` (or `http://127.0.0.1:8000/` when built)
- **In-App OpenAPI Docs**: Click the **OpenAPI Docs** tab inside the Vite UI

### 3. Generate Export Artifacts & Run 10-Scenario Simulation Report
```bat
set PYTHONPATH=backend\src
python scripts\generate_exports.py
```

### 4. Run Automated Tests
```bat
set PYTHONPATH=backend\src
python -m unittest discover -s backend\tests -v
```

---

## Documentation & Artifacts
- [PRD Analysis & Architecture](docs/PRD_ANALYSIS_AND_ARCHITECTURE.md)
- [Prompt Design & Guardrails](docs/PROMPT_DESIGN.md)
- [Iteration Log (`v1.0` -> `v1.2`)](docs/ITERATION_LOG.md)
- [CallKaro Competition Submission Guide](docs/COMPETITION_SUBMISSION.md)
- [Exported Agent JSON (`v1.2`)](exports/bluepoint_agent_v1.2.json)
- [CallKaro Package JSON (`v1.2`)](exports/callkaro_agent_package_v1.2.json)
