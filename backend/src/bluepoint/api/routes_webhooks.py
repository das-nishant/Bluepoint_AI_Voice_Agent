"""CallKaro webhook receiver and mid-call custom function tool endpoints."""

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import ValidationError
from sqlalchemy.orm import Session

from bluepoint.adapters.callkaro import CallKaroAdapter
from bluepoint.config import get_settings
from bluepoint.db.database import get_db
from bluepoint.schemas import DoNotCallRequest, FollowUpRequest, HumanEscalationRequest, SiteVisitRequest
from bluepoint.services.action_service import ActionService
from bluepoint.services.property_service import PropertyService

router = APIRouter(tags=["CallKaro Integration"])


def _verify_webhook_secret(secret_header: str | None) -> None:
    expected = get_settings().callkaro_webhook_secret
    if expected and secret_header != expected:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid webhook secret.")


@router.post("/api/v1/webhooks/callkaro")
def callkaro_webhook(
    payload: dict[str, Any],
    db: Session = Depends(get_db),
    x_webhook_secret: str | None = Header(default=None, alias="X-Webhook-Secret"),
) -> dict[str, Any]:
    """Handle CallKaro post-call webhooks (call_ended)."""
    _verify_webhook_secret(x_webhook_secret)
    try:
        return CallKaroAdapter(db).handle_call_ended_webhook(payload)
    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/api/v1/tools/callkaro/{tool_name}")
def callkaro_midcall_tool(
    tool_name: str,
    payload: dict[str, Any],
    db: Session = Depends(get_db),
    x_webhook_secret: str | None = Header(default=None, alias="X-Webhook-Secret"),
) -> dict[str, Any]:
    """Execute mid-call custom function calls invoked by CallKaro or external runtime."""
    _verify_webhook_secret(x_webhook_secret)
    prop_svc = PropertyService(db)
    act_svc = ActionService(db)

    try:
        if tool_name in ("lookup_property_facts", "check_availability_and_pricing"):
            prop_id = payload.get("property_id")
            prop = prop_svc.get_property(prop_id)
            result = prop.model_dump(mode="json")
            if config_filter := payload.get("configuration"):
                result["matched_configurations"] = [
                    c for c in result["configurations"] if c["name"].lower() == str(config_filter).lower()
                ]
            return {"ok": True, "tool": tool_name, "property": result}

        if tool_name == "request_site_visit":
            if "lead_id" not in payload or "property_id" not in payload:
                raise ValueError("lead_id and property_id are required.")
            req = SiteVisitRequest(
                lead_id=payload["lead_id"],
                call_id=payload.get("call_id"),
                property_id=payload["property_id"],
                preferred_date=payload.get("preferred_date"),
                preferred_slot=payload.get("preferred_slot"),
                customer_confirmed=bool(payload.get("customer_confirmed", True)),
                idempotency_key=payload.get("idempotency_key") or f"ck-visit-{payload['lead_id']}-{uuid.uuid4().hex[:6]}",
                simulate_failure=bool(payload.get("simulate_failure", False)),
            )
            return act_svc.create_site_visit_request(req).model_dump(mode="json")

        if tool_name == "create_follow_up":
            if "lead_id" not in payload:
                raise ValueError("lead_id is required.")
            req = FollowUpRequest(
                lead_id=payload["lead_id"],
                call_id=payload.get("call_id"),
                scheduled_for=payload.get("scheduled_for"),
                topic=payload.get("topic", "Property follow-up"),
                customer_agreed=bool(payload.get("customer_agreed", True)),
                idempotency_key=payload.get("idempotency_key") or f"ck-fu-{payload['lead_id']}-{uuid.uuid4().hex[:6]}",
            )
            return act_svc.create_follow_up(req).model_dump(mode="json")

        if tool_name == "record_do_not_call":
            if "lead_id" not in payload:
                raise ValueError("lead_id is required.")
            req = DoNotCallRequest(
                lead_id=payload["lead_id"],
                call_id=payload.get("call_id"),
                phone=payload.get("phone"),
                reason=payload.get("reason", "customer_requested_opt_out"),
                source="callkaro_midcall_tool",
                wrong_number=bool(payload.get("wrong_number", False)),
                idempotency_key=payload.get("idempotency_key"),
            )
            return act_svc.record_do_not_call(req).model_dump(mode="json")

        if tool_name == "request_human_escalation":
            if "lead_id" not in payload:
                raise ValueError("lead_id is required.")
            req = HumanEscalationRequest(
                lead_id=payload["lead_id"],
                call_id=payload.get("call_id"),
                reason=payload.get("reason", "Specialist assistance requested"),
                concerns=payload.get("concerns", []),
                idempotency_key=payload.get("idempotency_key"),
            )
            return act_svc.create_human_escalation(req).model_dump(mode="json")

    except KeyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Missing or unknown entity: {exc}") from exc
    except (ValueError, ValidationError) as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Unknown tool '{tool_name}'.")
