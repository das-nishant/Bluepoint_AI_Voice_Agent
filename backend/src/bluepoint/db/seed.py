"""Seed utility loading properties, sample leads, and agent versions idempotently."""

import json

from sqlalchemy.orm import Session

from bluepoint.config import BASE_DIR
from bluepoint.db.models import LeadModel, PropertyModel
from bluepoint.schemas import LeadCreate, PropertyCreate
from bluepoint.services.agent_registry import AgentRegistryService
from bluepoint.services.property_service import PropertyService

DATA_DIR = BASE_DIR / "data"


def seed_initial_data(db: Session) -> dict[str, int]:
    """Idempotently load bundled properties, sample leads, and agent versions."""
    prop_service = PropertyService(db)
    registry = AgentRegistryService(db)

    props_loaded = 0
    props_file = DATA_DIR / "properties.json"
    if props_file.exists():
        for raw in json.loads(props_file.read_text(encoding="utf-8")):
            prop_schema = PropertyCreate.model_validate(raw)
            if db.get(PropertyModel, prop_schema.property_id) is None:
                prop_service.upsert_property(prop_schema)
                props_loaded += 1

    leads_loaded = 0
    leads_file = DATA_DIR / "sample_leads.json"
    if leads_file.exists():
        for raw in json.loads(leads_file.read_text(encoding="utf-8")):
            lead_schema = LeadCreate.model_validate(raw)
            if lead_schema.lead_id and db.get(LeadModel, lead_schema.lead_id) is None:
                db.add(
                    LeadModel(
                        lead_id=lead_schema.lead_id,
                        customer_name=lead_schema.customer_name,
                        phone=lead_schema.phone,
                        property_id=lead_schema.property_id,
                        preferred_language=lead_schema.preferred_language,
                        enquiry_source=lead_schema.enquiry_source,
                        enquiry_timestamp=lead_schema.enquiry_timestamp,
                        contact_permission_status=lead_schema.contact_permission_status.value,
                        permission_source=lead_schema.permission_source,
                        permission_timestamp=lead_schema.permission_timestamp,
                        do_not_call=lead_schema.do_not_call,
                        budget_min=lead_schema.budget_min,
                        budget_max=lead_schema.budget_max,
                        budget_currency=lead_schema.budget_currency,
                        preferred_configuration=lead_schema.preferred_configuration,
                        preferred_location=lead_schema.preferred_location,
                        purchase_timeline=lead_schema.purchase_timeline,
                        notes=lead_schema.notes,
                    )
                )
                leads_loaded += 1
        if leads_loaded:
            db.commit()

    versions_loaded = len(registry.sync_bundled_versions())
    return {
        "properties_loaded": props_loaded,
        "leads_loaded": leads_loaded,
        "agent_versions_loaded": versions_loaded,
    }
