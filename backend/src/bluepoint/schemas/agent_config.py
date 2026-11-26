"""Versioned, re-importable agent configuration and CallKaro package schemas."""

from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, Field


class AgentToolDefinition(BaseModel):
    """Vendor-neutral tool definition used by the agent runtime and CallKaro adapter."""

    name: str
    description: str
    endpoint_path: str
    method: str = "POST"
    parameters: dict[str, Any]
    requires_customer_agreement: bool = False


class AgentGuardrailRule(BaseModel):
    """Explicit safety or factuality guardrail policy item."""

    rule_id: str
    trigger: str
    required_behavior: str
    enforced_in_code: bool = True


class AgentPromptSections(BaseModel):
    """Structured prompt template separated from runtime lead/property data."""

    identity_and_disclosure: str
    objective: str
    runtime_context_template: str
    conversation_strategy: list[str]
    qualification_rules: list[str]
    guardrails_prompt: list[str]
    tool_use_rules: list[str]
    output_contract_instructions: str


class AgentConfigSchema(BaseModel):
    """Full vendor-neutral re-importable agent configuration JSON (FR-21, FR-22)."""

    schema_version: str = "1.0"
    agent_id: str = "bluepoint-qualifier"
    agent_name: str = "Bluepoint AI Property Advisor"
    agent_version: str
    status: str = "ACTIVE"
    created_at: datetime
    changelog: str
    supported_languages: list[str] = Field(default_factory=lambda: ["en"])
    required_runtime_variables: list[str]
    prompt: AgentPromptSections
    guardrails: list[AgentGuardrailRule]
    tools: list[AgentToolDefinition]
    post_call_extraction_fields: dict[str, str]
    outcome_categories: list[str]


class CallKaroPackageSchema(BaseModel):
    """CallKaro-ready configuration package derived from the vendor-neutral agent config."""

    platform: str = "CallKaro AI"
    compatibility_note: str
    agent_name: str
    agent_version: str
    supported_languages: list[str]
    system_prompt_template: str
    initial_greeting_template: str
    metadata_variables: dict[str, str]
    custom_functions: list[dict[str, Any]]
    post_call_variables: dict[str, dict[str, str]]
    webhook_events: list[str]
    webhook_endpoint_path: str = "/api/v1/webhooks/callkaro"
    ck_cli_commands: dict[str, Any] = Field(default_factory=dict)
