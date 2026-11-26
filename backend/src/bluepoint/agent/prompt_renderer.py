"""Dynamic runtime prompt renderer separating templates from property and lead data."""

import re

from bluepoint.db.models import LeadModel
from bluepoint.schemas import AgentConfigSchema, PropertyRead, VerificationStatus
from bluepoint.services.property_service import PropertyService, format_inr


def build_runtime_variables(lead: LeadModel, prop: PropertyRead) -> dict[str, str]:
    """Assemble vendor-neutral runtime variables for a lead and resolved property."""
    if (
        prop.price_verification_status == VerificationStatus.VERIFIED
        and prop.approved_price_min is not None
        and prop.approved_price_max is not None
    ):
        price_display = (
            f"{format_inr(prop.approved_price_min)} to {format_inr(prop.approved_price_max)} "
            f"(verified from {prop.source_reference})"
        )
    else:
        price_display = "Unverified — do not state a numeric price; offer human confirmation."

    if prop.configurations:
        configs_str = "; ".join(
            f"{c.name} ({c.carpet_area_sqft or '?'} sq.ft, "
            f"{format_inr(c.price_min)}-{format_inr(c.price_max)}, status={c.availability_status.value})"
            for c in prop.configurations
        )
    else:
        configs_str = "Unverified"

    possession_str = (
        f"VERIFIED: {prop.possession_info}"
        if prop.possession_verification_status == VerificationStatus.VERIFIED and prop.possession_info
        else f"{prop.possession_verification_status.value}: Do not confirm any possession date."
    )

    legal_str = (
        f"VERIFIED: {prop.legal_registration_facts}"
        if prop.legal_verification_status == VerificationStatus.VERIFIED and prop.legal_registration_facts
        else f"{prop.legal_verification_status.value}: Do not confirm RERA or legal status; offer specialist follow-up."
    )

    if prop.is_fresh:
        availability_str = f"{prop.availability_status.value} ({prop.availability_note or 'Verified active'})"
    else:
        availability_str = "STALE_DATA: Property verification age exceeded; require live check or human follow-up."

    active_offers = PropertyService.get_active_authorized_offers(prop)
    if active_offers:
        offers_str = "; ".join(
            f"[{o.offer_id}] {o.title}: {o.description} ({o.conditions})"
            for o in active_offers
        )
    else:
        offers_str = "NONE — No cash discounts or waivers are authorized."

    return {
        "lead_id": lead.lead_id,
        "customer_name": lead.customer_name,
        "preferred_language": lead.preferred_language or "en",
        "enquiry_source": lead.enquiry_source,
        "property_id": prop.property_id,
        "property_name": prop.property_name,
        "city": prop.city,
        "location": prop.location,
        "property_type": prop.property_type,
        "approved_price_range_display": price_display,
        "configurations_summary": configs_str,
        "amenities_summary": ", ".join(prop.amenities) if prop.amenities else "None listed",
        "possession_summary": possession_str,
        "availability_summary": availability_str,
        "legal_summary": legal_str,
        "authorized_offers_summary": offers_str,
        "last_verified_at": prop.last_verified_at.isoformat(),
    }


def _substitute(template: str, variables: dict[str, str]) -> str:
    def repl(match: re.Match[str]) -> str:
        key = match.group(1).strip()
        return variables.get(key, f"[{key}:UNKNOWN]")

    return re.sub(r"\{\{\s*([a-zA-Z0-9_]+)\s*\}\}", repl, template)


def render_system_prompt(config: AgentConfigSchema, lead: LeadModel, prop: PropertyRead) -> str:
    """Render complete prompt text strictly from versioned config + runtime variables."""
    variables = build_runtime_variables(lead, prop)
    sections = [
        f"## IDENTITY & DISCLOSURE\n{_substitute(config.prompt.identity_and_disclosure, variables)}",
        f"## OBJECTIVE\n{_substitute(config.prompt.objective, variables)}",
        f"## RUNTIME CONTEXT\n{_substitute(config.prompt.runtime_context_template, variables)}",
        "## CONVERSATION STRATEGY\n"
        + "\n".join(_substitute(line, variables) for line in config.prompt.conversation_strategy),
        "## QUALIFICATION RULES\n"
        + "\n".join(_substitute(line, variables) for line in config.prompt.qualification_rules),
        "## GUARDRAILS\n"
        + "\n".join(_substitute(line, variables) for line in config.prompt.guardrails_prompt),
        "## TOOL-USE RULES\n"
        + "\n".join(_substitute(line, variables) for line in config.prompt.tool_use_rules),
        f"## OUTPUT CONTRACT\n{_substitute(config.prompt.output_contract_instructions, variables)}",
    ]
    return "\n\n".join(sections)
