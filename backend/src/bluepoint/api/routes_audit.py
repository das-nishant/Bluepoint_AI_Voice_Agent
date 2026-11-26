"""Consent/action audit logs and dashboard metrics endpoints."""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from bluepoint.api.dependencies import require_api_key
from bluepoint.db.database import get_db
from bluepoint.db.models import (
    ActionAuditModel,
    CallModel,
    ConsentAuditModel,
    LeadModel,
    PropertyModel,
    SuppressionEntryModel,
)
from bluepoint.schemas import ActionAuditSchema, ConsentEventSchema

router = APIRouter(prefix="/api/v1", tags=["Audit & Dashboard"], dependencies=[Depends(require_api_key)])


@router.get("/audit/consent", response_model=list[ConsentEventSchema])
def list_consent_audits(db: Session = Depends(get_db)) -> list[ConsentEventSchema]:
    """Return consent, eligibility gate, opt-out, and wrong-number audit logs."""
    stmt = select(ConsentAuditModel).order_by(ConsentAuditModel.created_at.desc())
    rows = db.scalars(stmt).all()
    return [
        ConsentEventSchema(
            event_id=r.event_id,
            lead_id=r.lead_id,
            call_id=r.call_id,
            event_type=r.event_type,
            allowed=r.allowed,
            reason=r.reason,
            permission_source=r.permission_source,
            permission_version=r.permission_version,
            channel=r.channel,
            purpose=r.purpose,
            status=r.status,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.get("/audit/actions", response_model=list[ActionAuditSchema])
def list_action_audits(db: Session = Depends(get_db)) -> list[ActionAuditSchema]:
    """Return idempotent action audit log."""
    stmt = select(ActionAuditModel).order_by(ActionAuditModel.created_at.desc())
    rows = db.scalars(stmt).all()
    return [
        ActionAuditSchema(
            action_id=r.action_id,
            idempotency_key=r.idempotency_key,
            call_id=r.call_id,
            lead_id=r.lead_id,
            action_type=r.action_type,
            request_payload=r.request_payload or {},
            result_status=r.result_status,
            provider_reference=r.provider_reference,
            error_details=r.error_details,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.get("/dashboard/summary")
def dashboard_summary(db: Session = Depends(get_db)) -> dict[str, object]:
    """Return operational metrics for the Sales & QA Ops Console."""
    leads = db.scalars(select(LeadModel)).all()
    calls = db.scalars(select(CallModel)).all()
    props = db.scalars(select(PropertyModel)).all()
    suppressions = db.scalars(select(SuppressionEntryModel).where(SuppressionEntryModel.active.is_(True))).all()
    actions = db.scalars(select(ActionAuditModel)).all()
    consents = db.scalars(select(ConsentAuditModel)).all()

    outcome_breakdown: dict[str, int] = {}
    for c in calls:
        key = c.outcome or "PENDING"
        outcome_breakdown[key] = outcome_breakdown.get(key, 0) + 1

    return {
        "properties_count": len(props),
        "leads_count": len(leads),
        "calls_count": len(calls),
        "active_suppressions_count": len(suppressions),
        "actions_count": len(actions),
        "consent_events_count": len(consents),
        "blocked_eligibility_checks": sum(1 for e in consents if e.event_type == "ELIGIBILITY_CHECK" and not e.allowed),
        "outcome_breakdown": outcome_breakdown,
    }
