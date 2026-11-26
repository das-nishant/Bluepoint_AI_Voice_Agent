"""Agent version management, export/import, and CallKaro configuration packager (FR-21, FR-22)."""

import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from bluepoint.config import BASE_DIR, get_settings
from bluepoint.db.models import AgentVersionModel
from bluepoint.schemas import AgentConfigSchema, CallKaroPackageSchema

PROMPTS_DIR = BASE_DIR / "prompts"


class AgentRegistryService:
    """Stores, exports, imports, and translates versioned agent configurations."""

    def __init__(self, db: Session):
        self.db = db

    def sync_bundled_versions(self) -> list[str]:
        """Load or refresh bundled JSON agent versions from prompts/ into the database."""
        synced: list[str] = []
        if not PROMPTS_DIR.exists():
            return synced
        for file_path in sorted(PROMPTS_DIR.glob("agent_v*.json")):
            raw = json.loads(file_path.read_text(encoding="utf-8"))
            cfg = AgentConfigSchema.model_validate(raw)
            payload = cfg.model_dump(mode="json")
            existing = self.db.get(AgentVersionModel, cfg.agent_version)
            if existing is None:
                self.db.add(
                    AgentVersionModel(
                        agent_version=cfg.agent_version,
                        agent_id=cfg.agent_id,
                        agent_name=cfg.agent_name,
                        status=cfg.status,
                        changelog=cfg.changelog,
                        config_json=payload,
                    )
                )
                synced.append(cfg.agent_version)
            elif existing.config_json != payload:
                existing.agent_id = cfg.agent_id
                existing.agent_name = cfg.agent_name
                existing.status = cfg.status
                existing.changelog = cfg.changelog
                existing.config_json = payload
                synced.append(cfg.agent_version)
        if synced:
            self.db.commit()
        return synced

    def get_version(self, agent_version: str | None = None) -> AgentConfigSchema:
        version = agent_version or get_settings().default_agent_version
        record = self.db.get(AgentVersionModel, version)
        if record is None:
            # Fallback to file if DB wasn't synced yet
            file_path = PROMPTS_DIR / f"agent_{version}.json"
            if file_path.exists():
                return AgentConfigSchema.model_validate(json.loads(file_path.read_text(encoding="utf-8")))
            raise KeyError(f"Agent version '{version}' not found.")
        return AgentConfigSchema.model_validate(record.config_json)

    def list_versions(self) -> list[AgentConfigSchema]:
        stmt = select(AgentVersionModel).order_by(AgentVersionModel.agent_version)
        return [AgentConfigSchema.model_validate(r.config_json) for r in self.db.scalars(stmt).all()]

    def import_config(self, config: AgentConfigSchema) -> AgentConfigSchema:
        """Import and validate a re-importable agent configuration JSON."""
        existing = self.db.get(AgentVersionModel, config.agent_version)
        payload = config.model_dump(mode="json")
        if existing is None:
            self.db.add(
                AgentVersionModel(
                    agent_version=config.agent_version,
                    agent_id=config.agent_id,
                    agent_name=config.agent_name,
                    status=config.status,
                    changelog=config.changelog,
                    config_json=payload,
                )
            )
        else:
            existing.agent_id = config.agent_id
            existing.agent_name = config.agent_name
            existing.status = config.status
            existing.changelog = config.changelog
            existing.config_json = payload
        self.db.commit()
        return config

    def export_config(self, agent_version: str | None = None) -> AgentConfigSchema:
        """Export full vendor-neutral re-importable agent JSON."""
        return self.get_version(agent_version)

    def build_callkaro_package(
        self,
        agent_version: str | None = None,
        webhook_base_url: str = "https://your-backend-domain.example.com",
        sample_property_id: str = "PROP-0001",
    ) -> CallKaroPackageSchema:
        """Build a CallKaro-mapped setup package using verified CallKaro placeholders, tools, and ck CLI commands."""
        cfg = self.get_version(agent_version)
        prompt_parts = [
            f"# IDENTITY & DISCLOSURE\n{cfg.prompt.identity_and_disclosure}",
            f"# OBJECTIVE\n{cfg.prompt.objective}",
            f"# RUNTIME CONTEXT\n{cfg.prompt.runtime_context_template}",
            "# CONVERSATION STRATEGY\n" + "\n".join(cfg.prompt.conversation_strategy),
            "# QUALIFICATION RULES\n" + "\n".join(cfg.prompt.qualification_rules),
            "# GUARDRAILS (STRICT)\n" + "\n".join(cfg.prompt.guardrails_prompt),
            "# TOOL USE RULES\n" + "\n".join(cfg.prompt.tool_use_rules),
            f"# POST-CALL OUTPUT\n{cfg.prompt.output_contract_instructions}",
        ]
        system_prompt_template = "\n\n".join(prompt_parts)
        initial_greeting = (
            "Hello, am I speaking with {{customer_name}}? This is Bluepoint AI, an automated assistant "
            "calling on behalf of Bluepoint Homes. Is this a convenient moment for a quick two-minute call?"
        )
        metadata_vars = {var: f"{{{{{var}}}}}" for var in cfg.required_runtime_variables}
        custom_functions = [
            {
                "name": tool.name,
                "description": tool.description,
                "method": tool.method,
                "webhook_url": f"{webhook_base_url.rstrip('/')}{tool.endpoint_path}",
                "parameters": tool.parameters,
            }
            for tool in cfg.tools
        ]
        post_call_vars = {
            field: {"type": "string", "description": desc}
            for field, desc in cfg.post_call_extraction_fields.items()
        }

        # Build exact Page 6 CallKaro `ck` CLI commands populated with all required runtime variables
        from bluepoint.agent.prompt_renderer import build_runtime_variables
        from bluepoint.db.models import LeadModel, PropertyModel
        from bluepoint.services.property_service import PropertyService

        prop_var_examples: dict[str, str] = {}
        prop_row = self.db.get(PropertyModel, sample_property_id)
        if prop_row is not None:
            prop_read = PropertyService(self.db).to_read_model(prop_row)
            sample_lead = LeadModel(
                lead_id="LEAD-0001",
                customer_name="Test Buyer",
                phone="+919830011223",
                property_id=prop_read.property_id,
                preferred_language="en",
                enquiry_source="Website Enquiry Form",
                enquiry_timestamp=prop_read.last_verified_at,
                contact_permission_status="GRANTED",
            )
            prop_var_examples = build_runtime_variables(sample_lead, prop_read)
        var_flags = " ".join(
            f'--var {k}="{str(v).replace(chr(34), chr(39))}"' for k, v in prop_var_examples.items()
        )
        ck_cli_commands = {
            "check_auth": "ck whoami",
            "make_test_call": (
                f"ck calls make --agent <agentId> --to <your-verified-number> --test --versions <versionId> {var_flags}".strip()
            ),
            "get_recording_url": "ck calls get <callId> --json",
            "final_export": "ck agents export <agentId> --versions <versionId> --file submission.json",
        }

        return CallKaroPackageSchema(
            compatibility_note=(
                "Mapped to CallKaro outbound API metadata ({{variable}} placeholders), mid-call custom function "
                "webhooks, call_ended post-call extraction fields, and the official ck CLI workflow "
                "(ck whoami / ck calls make --test / ck calls get / ck agents export)."
            ),
            agent_name=cfg.agent_name,
            agent_version=cfg.agent_version,
            supported_languages=cfg.supported_languages,
            system_prompt_template=system_prompt_template,
            initial_greeting_template=initial_greeting,
            metadata_variables=metadata_vars,
            custom_functions=custom_functions,
            post_call_variables=post_call_vars,
            webhook_events=["call_ended"],
            webhook_endpoint_path="/api/v1/webhooks/callkaro",
            ck_cli_commands=ck_cli_commands,
        )
