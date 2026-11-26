"""Agent configuration export/import, versioning, and simulation endpoints."""

from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from bluepoint.api.dependencies import require_api_key
from bluepoint.db.database import get_db
from bluepoint.schemas import AgentConfigSchema, CallKaroPackageSchema
from bluepoint.services.agent_registry import AgentRegistryService
from bluepoint.simulation.runner import SimulationReport, SimulationRunner
from bluepoint.simulation.scenarios import SCENARIOS

router = APIRouter(tags=["Agent Config & Simulations"], dependencies=[Depends(require_api_key)])


class SimulationRunRequest(BaseModel):
    agent_version: str = "v1.2"
    scenario_ids: list[str] | None = None


@router.get("/api/v1/agent/versions", response_model=list[AgentConfigSchema])
def list_agent_versions(db: Session = Depends(get_db)) -> list[AgentConfigSchema]:
    """List all preserved agent versions."""
    svc = AgentRegistryService(db)
    svc.sync_bundled_versions()
    return svc.list_versions()


@router.get("/api/v1/agent/export", response_model=AgentConfigSchema)
def export_agent_config(
    version: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> AgentConfigSchema:
    """Export full vendor-neutral re-importable agent JSON (FR-22)."""
    svc = AgentRegistryService(db)
    svc.sync_bundled_versions()
    try:
        return svc.export_config(version)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/api/v1/agent/export/callkaro", response_model=CallKaroPackageSchema)
def export_callkaro_package(
    version: str | None = Query(default=None),
    webhook_base_url: str = Query(default="https://your-backend-domain.example.com"),
    db: Session = Depends(get_db),
) -> CallKaroPackageSchema:
    """Export CallKaro-mapped system prompt, {{metadata}} variables, custom functions, and webhook config."""
    svc = AgentRegistryService(db)
    svc.sync_bundled_versions()
    try:
        return svc.build_callkaro_package(version, webhook_base_url=webhook_base_url)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/api/v1/agent/import", response_model=AgentConfigSchema, status_code=status.HTTP_201_CREATED)
def import_agent_config(payload: AgentConfigSchema, db: Session = Depends(get_db)) -> AgentConfigSchema:
    """Validate and re-import an agent configuration JSON."""
    return AgentRegistryService(db).import_config(payload)


@router.get("/api/v1/simulations/scenarios")
def list_simulation_scenarios() -> list[dict[str, object]]:
    """Return metadata for the 10 PRD simulation test scenarios."""
    return [
        {
            "scenario_id": s.scenario_id,
            "title": s.title,
            "property_id": s.property_id,
            "objective": s.objective,
            "expected_outcome": s.expected_outcome,
            "customer_script": s.customer_script,
        }
        for s in SCENARIOS
    ]


@router.post("/api/v1/simulations/run", response_model=SimulationReport)
def run_simulations(
    payload: SimulationRunRequest | None = None,
    db: Session = Depends(get_db),
) -> SimulationReport:
    """Execute TC-01..TC-10 (or selected subset) against live DB services."""
    req = payload or SimulationRunRequest()
    try:
        return SimulationRunner(db).run_all(
            agent_version=req.agent_version,
            scenario_ids=req.scenario_ids,
        )
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
