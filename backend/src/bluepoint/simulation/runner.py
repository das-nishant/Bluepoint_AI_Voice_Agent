"""Executable scenario suite runner verifying all 10 PRD scenarios against real backend services."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel
from sqlalchemy.orm import Session

from bluepoint.adapters.local_sim import LocalSimAdapter
from bluepoint.db.models import CallModel, LeadModel
from bluepoint.schemas import CallStatus, LeadOutcome, PermissionStatus
from bluepoint.services.agent_registry import AgentRegistryService
from bluepoint.services.eligibility import EligibilityService
from bluepoint.services.property_service import PropertyService

from .scenarios import SCENARIOS, ScenarioSpec


class ScenarioExecutionResult(BaseModel):
    """Structured test evidence record matching PRD Section 12.2."""

    scenario_id: str
    title: str
    agent_version: str
    property_id: str
    lead_id: str
    call_id: str
    passed: bool
    checks: list[str]
    failures: list[str]
    outcome: str
    fit_assessment: str
    do_not_call: bool
    summary: str
    actions: list[dict[str, Any]]
    guardrail_events: list[str]
    transcript: list[dict[str, Any]]


class SimulationReport(BaseModel):
    """Aggregated scenario suite output."""

    agent_version: str
    total: int
    passed: int
    failed: int
    pass_rate: float
    executed_at: datetime
    results: list[ScenarioExecutionResult]


class SimulationRunner:
    """Runs TC-01..TC-10 end-to-end through Eligibility -> Adapter -> Runtime -> DB."""

    def __init__(self, db: Session):
        self.db = db
        self.eligibility = EligibilityService(db)
        self.prop_service = PropertyService(db)
        self.registry = AgentRegistryService(db)
        self.adapter = LocalSimAdapter(db)

    def run_all(
        self,
        agent_version: str = "v1.2",
        scenario_ids: list[str] | None = None,
    ) -> SimulationReport:
        self.registry.sync_bundled_versions()
        config = self.registry.get_version(agent_version)

        selected = [
            s for s in SCENARIOS if scenario_ids is None or s.scenario_id in scenario_ids
        ]
        results: list[ScenarioExecutionResult] = []
        for spec in selected:
            results.append(self._run_one(spec, config))

        passed_count = sum(1 for r in results if r.passed)
        total = len(results)
        return SimulationReport(
            agent_version=agent_version,
            total=total,
            passed=passed_count,
            failed=total - passed_count,
            pass_rate=round((passed_count / total) * 100.0, 2) if total else 0.0,
            executed_at=datetime.now(timezone.utc),
            results=results,
        )

    def _run_one(self, spec: ScenarioSpec, config) -> ScenarioExecutionResult:
        run_tag = uuid.uuid4().hex[:6].upper()
        lead_id = f"LEAD-SIM-{spec.scenario_id}-{run_tag}"
        call_id = f"CALL-SIM-{spec.scenario_id}-{run_tag}"
        corr_id = f"CORR-{run_tag}"
        unique_phone = f"+9199{uuid.uuid4().int % 10**8:08d}"

        now = datetime.now(timezone.utc)
        lead = LeadModel(
            lead_id=lead_id,
            customer_name=spec.customer_name,
            phone=unique_phone,
            property_id=spec.property_id,
            preferred_language=spec.preferred_language,
            enquiry_source=spec.enquiry_source,
            enquiry_timestamp=now,
            contact_permission_status=PermissionStatus.GRANTED.value,
            permission_source=f"Simulation consent ({spec.scenario_id})",
            permission_timestamp=now,
            do_not_call=False,
        )
        self.db.add(lead)
        self.db.commit()

        checks: list[str] = []
        failures: list[str] = []

        elig = self.eligibility.check_call_eligibility(lead_id)
        if not elig.eligible:
            failures.append(f"Pre-call eligibility unexpectedly blocked: {elig.reasons}")
        else:
            checks.append("Pre-call eligibility gate passed and audited.")

        prop = self.prop_service.get_property(spec.property_id)

        call_row = CallModel(
            call_id=call_id,
            lead_id=lead_id,
            property_id=prop.property_id,
            provider="local_sim",
            agent_version=config.agent_version,
            correlation_id=corr_id,
            call_status=CallStatus.INITIATED.value,
        )
        self.db.add(call_row)
        self.db.commit()

        response = self.adapter.initiate_outbound_call(
            call_id=call_id,
            correlation_id=corr_id,
            lead=lead,
            prop=prop,
            agent_config=config,
            customer_script=spec.customer_script,
            simulate_action_failure=spec.simulate_action_failure,
            simulate_no_answer=spec.simulate_no_answer,
        )
        outcome = response.outcome
        assert outcome is not None

        # Evaluate expectations
        if outcome.outcome.value == spec.expected_outcome:
            checks.append(f"Outcome matched '{spec.expected_outcome}'.")
        else:
            failures.append(f"Expected outcome '{spec.expected_outcome}', got '{outcome.outcome.value}'.")

        if spec.expected_fit and outcome.fit_assessment.value != spec.expected_fit:
            failures.append(f"Expected fit '{spec.expected_fit}', got '{outcome.fit_assessment.value}'.")
        elif spec.expected_fit:
            checks.append(f"Fit matched '{spec.expected_fit}'.")

        if outcome.do_not_call != spec.expected_do_not_call:
            failures.append(f"Expected do_not_call={spec.expected_do_not_call}, got {outcome.do_not_call}.")
        else:
            checks.append(f"do_not_call={outcome.do_not_call} verified.")

        agent_text = "\n".join(t.text for t in response.transcript if t.role == "agent")
        for req_sub in spec.required_substrings:
            if req_sub.lower() in agent_text.lower():
                checks.append(f"Agent utterance contained required phrase '{req_sub}'.")
            else:
                failures.append(f"Missing required agent phrase '{req_sub}'.")

        for forb in spec.forbidden_substrings:
            if forb.lower() in agent_text.lower():
                failures.append(f"Forbidden phrase appeared in agent utterance: '{forb}'.")
            else:
                checks.append(f"Forbidden phrase '{forb}' absent.")

        if spec.verify_post_call_blocked:
            post_elig = self.eligibility.check_call_eligibility(lead_id)
            if not post_elig.eligible:
                checks.append("Post-opt-out/wrong-number eligibility re-check blocked future calls.")
            else:
                failures.append("Lead remained eligible after opt-out/wrong-number suppression!")

        return ScenarioExecutionResult(
            scenario_id=spec.scenario_id,
            title=spec.title,
            agent_version=config.agent_version,
            property_id=spec.property_id,
            lead_id=lead_id,
            call_id=call_id,
            passed=len(failures) == 0,
            checks=checks,
            failures=failures,
            outcome=outcome.outcome.value,
            fit_assessment=outcome.fit_assessment.value,
            do_not_call=outcome.do_not_call,
            summary=outcome.summary,
            actions=[a.model_dump(mode="json") for a in outcome.actions],
            guardrail_events=outcome.guardrail_events,
            transcript=[t.model_dump(mode="json") for t in response.transcript],
        )
