"""Idempotent downstream business action endpoints."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from bluepoint.api.dependencies import require_api_key
from bluepoint.db.database import get_db
from bluepoint.schemas import (
    ActionResponse,
    DoNotCallRequest,
    FollowUpRequest,
    HumanEscalationRequest,
    SiteVisitRequest,
)
from bluepoint.services.action_service import ActionService

router = APIRouter(prefix="/api/v1/actions", tags=["Actions"], dependencies=[Depends(require_api_key)])


@router.post("/site-visits", response_model=ActionResponse)
def request_site_visit(payload: SiteVisitRequest, db: Session = Depends(get_db)) -> ActionResponse:
    """Submit an idempotent site-visit request (REQUESTED vs CONFIRMED vs FAILED)."""
    try:
        return ActionService(db).create_site_visit_request(payload)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/follow-ups", response_model=ActionResponse)
def create_follow_up(payload: FollowUpRequest, db: Session = Depends(get_db)) -> ActionResponse:
    """Create an agreed, idempotent follow-up task."""
    try:
        return ActionService(db).create_follow_up(payload)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/do-not-call", response_model=ActionResponse)
def record_do_not_call(payload: DoNotCallRequest, db: Session = Depends(get_db)) -> ActionResponse:
    """Record immediate durable Do Not Call or wrong-number suppression."""
    try:
        return ActionService(db).record_do_not_call(payload)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/human-escalations", response_model=ActionResponse)
def request_human_escalation(payload: HumanEscalationRequest, db: Session = Depends(get_db)) -> ActionResponse:
    """Create a human specialist follow-up request."""
    try:
        return ActionService(db).create_human_escalation(payload)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
