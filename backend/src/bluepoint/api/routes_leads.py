"""Lead ingestion and retrieval endpoints (FR-01)."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from bluepoint.api.dependencies import require_api_key
from bluepoint.db.database import get_db
from bluepoint.db.models import LeadModel, PropertyModel
from bluepoint.schemas import LeadCreate, LeadOutcome, LeadRead, PermissionStatus, PurchaseIntent
from bluepoint.services.eligibility import EligibilityService

router = APIRouter(prefix="/api/v1/leads", tags=["Leads"], dependencies=[Depends(require_api_key)])


def _to_lead_read(lead: LeadModel, suppressed_by_phone: bool) -> LeadRead:
    return LeadRead(
        lead_id=lead.lead_id,
        customer_name=lead.customer_name,
        phone=lead.phone,
        property_id=lead.property_id,
        preferred_language=lead.preferred_language,
        enquiry_source=lead.enquiry_source,
        enquiry_timestamp=lead.enquiry_timestamp,
        contact_permission_status=PermissionStatus(lead.contact_permission_status),
        permission_source=lead.permission_source,
        permission_timestamp=lead.permission_timestamp,
        do_not_call=lead.do_not_call,
        wrong_number_flagged=lead.wrong_number_flagged,
        budget_min=lead.budget_min,
        budget_max=lead.budget_max,
        budget_currency=lead.budget_currency,
        preferred_configuration=lead.preferred_configuration,
        preferred_location=lead.preferred_location,
        purchase_timeline=lead.purchase_timeline,
        purchase_intent=PurchaseIntent(lead.purchase_intent or PurchaseIntent.UNKNOWN.value),
        financing_preference=lead.financing_preference,
        site_visit_interest=lead.site_visit_interest,
        decision_context=lead.decision_context,
        lead_status=LeadOutcome(lead.lead_status or LeadOutcome.NEW.value),
        notes=lead.notes,
        suppressed_by_phone_list=suppressed_by_phone,
        created_at=lead.created_at,
        updated_at=lead.updated_at,
    )


@router.post("", response_model=LeadRead, status_code=status.HTTP_201_CREATED)
def create_lead(payload: LeadCreate, db: Session = Depends(get_db)) -> LeadRead:
    """Ingest a lead associated with an explicit property_id."""
    if db.get(PropertyModel, payload.property_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Property '{payload.property_id}' does not exist.",
        )

    lead_id = payload.lead_id or f"LEAD-{uuid.uuid4().hex[:8].upper()}"
    if db.get(LeadModel, lead_id) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Lead '{lead_id}' already exists.",
        )

    model = LeadModel(
        lead_id=lead_id,
        customer_name=payload.customer_name,
        phone=payload.phone,
        property_id=payload.property_id,
        preferred_language=payload.preferred_language,
        enquiry_source=payload.enquiry_source,
        enquiry_timestamp=payload.enquiry_timestamp,
        contact_permission_status=payload.contact_permission_status.value,
        permission_source=payload.permission_source,
        permission_timestamp=payload.permission_timestamp,
        do_not_call=payload.do_not_call,
        budget_min=payload.budget_min,
        budget_max=payload.budget_max,
        budget_currency=payload.budget_currency,
        preferred_configuration=payload.preferred_configuration,
        preferred_location=payload.preferred_location,
        purchase_timeline=payload.purchase_timeline,
        notes=payload.notes,
    )
    db.add(model)
    db.commit()
    db.refresh(model)

    suppressed = EligibilityService(db).is_phone_suppressed(model.phone)
    return _to_lead_read(model, suppressed)


@router.get("", response_model=list[LeadRead])
def list_leads(db: Session = Depends(get_db)) -> list[LeadRead]:
    """List leads with suppression status."""
    elig = EligibilityService(db)
    leads = db.scalars(select(LeadModel).order_by(LeadModel.created_at.desc())).all()
    return [_to_lead_read(lead, elig.is_phone_suppressed(lead.phone)) for lead in leads]


@router.get("/{lead_id}", response_model=LeadRead)
def get_lead(lead_id: str, db: Session = Depends(get_db)) -> LeadRead:
    """Retrieve a single lead and its current suppression status."""
    lead = db.get(LeadModel, lead_id)
    if lead is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Lead '{lead_id}' not found.")
    suppressed = EligibilityService(db).is_phone_suppressed(lead.phone)
    return _to_lead_read(lead, suppressed)
