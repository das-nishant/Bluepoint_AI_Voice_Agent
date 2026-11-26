"""Outbound call initiation, inspection, and outcome persistence endpoints."""

import uuid

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from bluepoint.adapters.callkaro import CallKaroAdapter, CallKaroConfigurationError
from bluepoint.adapters.local_sim import LocalSimAdapter
from bluepoint.api.dependencies import require_api_key
from bluepoint.config import get_settings
from bluepoint.db.database import get_db
from bluepoint.db.models import CallModel, LeadModel
from bluepoint.schemas import (
    CallInitiateRequest,
    CallInitiateResponse,
    CallOutcomeSchema,
    CallRecordRead,
    CallStatus,
)
from bluepoint.services.agent_registry import AgentRegistryService
from bluepoint.services.call_service import CallService
from bluepoint.services.eligibility import EligibilityService
from bluepoint.services.property_service import PropertyService

router = APIRouter(prefix="/api/v1/calls", tags=["Calls"], dependencies=[Depends(require_api_key)])


@router.post("", response_model=CallInitiateResponse, status_code=status.HTTP_201_CREATED)
def initiate_call(
    payload: CallInitiateRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> CallInitiateResponse:
    """Run hard eligibility gate and initiate outbound call via selected provider adapter."""
    eligibility_result = EligibilityService(db).check_call_eligibility(payload.lead_id)
    if not eligibility_result.eligible:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "message": "Outbound call blocked by eligibility/suppression gate.",
                "reasons": eligibility_result.reasons,
                "audit_event_id": eligibility_result.audit_event_id,
            },
        )

    lead = db.get(LeadModel, payload.lead_id)
    assert lead is not None
    prop = PropertyService(db).get_property(lead.property_id)
    registry = AgentRegistryService(db)
    registry.sync_bundled_versions()
    try:
        agent_config = registry.get_version(payload.agent_version)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    provider_name = payload.provider or get_settings().voice_provider
    adapter = CallKaroAdapter(db) if provider_name == "callkaro" else LocalSimAdapter(db)

    call_id = f"CALL-{uuid.uuid4().hex[:8].upper()}"
    correlation_id = getattr(request.state, "correlation_id", f"CORR-{uuid.uuid4().hex[:8].upper()}")

    call_row = CallModel(
        call_id=call_id,
        lead_id=lead.lead_id,
        property_id=prop.property_id,
        provider=adapter.provider_name,
        agent_version=agent_config.agent_version,
        correlation_id=correlation_id,
        call_status=CallStatus.INITIATED.value,
    )
    db.add(call_row)
    db.commit()

    try:
        return adapter.initiate_outbound_call(
            call_id=call_id,
            correlation_id=correlation_id,
            lead=lead,
            prop=prop,
            agent_config=agent_config,
            customer_script=payload.customer_script or None,
            simulate_action_failure=payload.simulate_action_failure,
            simulate_no_answer=payload.simulate_no_answer,
        )
    except CallKaroConfigurationError as exc:
        call_row.call_status = CallStatus.FAILED.value
        call_row.failure_reason = str(exc)
        db.commit()
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except httpx.HTTPError as exc:
        call_row.call_status = CallStatus.FAILED.value
        call_row.failure_reason = f"CallKaro API request error: {exc}"
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Voice provider request failed: {exc}",
        ) from exc


@router.get("", response_model=list[CallRecordRead])
def list_calls(db: Session = Depends(get_db)) -> list[CallRecordRead]:
    """List recorded calls newest first."""
    return CallService(db).list_calls()


@router.get("/{call_id}", response_model=CallRecordRead)
def get_call(call_id: str, db: Session = Depends(get_db)) -> CallRecordRead:
    """Retrieve a single call with transcript and structured outcome."""
    try:
        return CallService(db).get_call(call_id)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/{call_id}/outcome", response_model=CallRecordRead)
def persist_call_outcome(
    call_id: str,
    payload: CallOutcomeSchema,
    db: Session = Depends(get_db),
) -> CallRecordRead:
    """Persist structured Appendix A outcome for a call."""
    if payload.call_id != call_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Path call_id does not match payload call_id.",
        )
    try:
        return CallService(db).save_outcome(payload)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
