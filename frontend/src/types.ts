export interface DashboardSummary {
  properties_count: number;
  leads_count: number;
  calls_count: number;
  active_suppressions_count: number;
  actions_count: number;
  consent_events_count: number;
  blocked_eligibility_checks: number;
  outcome_breakdown: Record<string, number>;
}

export interface ConfigurationSpec {
  name: string;
  carpet_area_sqft: number | null;
  price_min: number | null;
  price_max: number | null;
  currency: string;
  availability_status: string;
  available_units_verified: number | null;
}

export interface AuthorizedOffer {
  offer_id: string;
  title: string;
  description: string;
  conditions: string;
  verified: boolean;
  valid_until: string | null;
}

export interface PropertyRead {
  property_id: string;
  property_name: string;
  city: string;
  location: string;
  property_type: string;
  configurations: ConfigurationSpec[];
  approved_price_min: number | null;
  approved_price_max: number | null;
  currency: string;
  price_verification_status: string;
  amenities: string[];
  possession_info: string | null;
  possession_verification_status: string;
  availability_status: string;
  availability_note: string | null;
  legal_registration_facts: string | null;
  legal_verification_status: string;
  authorized_offers: AuthorizedOffer[];
  highlights: string[];
  source_reference: string;
  last_verified_at: string;
  data_status: string;
  is_fresh: boolean;
  freshness_age_days: number;
}

export interface LeadRead {
  lead_id: string;
  customer_name: string;
  phone: string;
  property_id: string;
  preferred_language: string;
  enquiry_source: string;
  enquiry_timestamp: string;
  contact_permission_status: string;
  permission_source: string | null;
  permission_timestamp: string | null;
  do_not_call: boolean;
  wrong_number_flagged: boolean;
  budget_min: number | null;
  budget_max: number | null;
  budget_currency: string;
  preferred_configuration: string | null;
  preferred_location: string | null;
  purchase_timeline: string | null;
  purchase_intent: string;
  site_visit_interest: string | null;
  lead_status: string;
  suppressed_by_phone_list: boolean;
  created_at: string;
}

export interface TranscriptTurn {
  role: "agent" | "customer" | "tool" | "system";
  text: string;
  timestamp: string | null;
  language: string;
  tool_calls: Array<Record<string, unknown>>;
  guardrail_flags: string[];
}

export interface ActionResultItem {
  type: string;
  status: string;
  reference: string | null;
  message: string | null;
}

export interface CallOutcomeSchema {
  call_id: string;
  lead_id: string;
  property_id: string;
  agent_version: string;
  call_status: string;
  outcome: string;
  fit_assessment: string;
  qualification: Record<string, unknown>;
  customer_concerns: string[];
  actions: ActionResultItem[];
  do_not_call: boolean;
  summary: string;
  human_follow_up_required: boolean;
  guardrail_events: string[];
}

export interface CallRecordRead {
  call_id: string;
  lead_id: string;
  property_id: string;
  provider: string;
  agent_version: string;
  call_status: string;
  outcome: string | null;
  fit_assessment: string;
  summary: string | null;
  actions: ActionResultItem[];
  guardrail_events: string[];
  do_not_call: boolean;
  human_follow_up_required: boolean;
  transcript: TranscriptTurn[];
}

export interface CallInitiateResponse {
  call_id: string;
  lead_id: string;
  property_id: string;
  provider: string;
  call_status: string;
  outcome: CallOutcomeSchema | null;
  transcript: TranscriptTurn[];
}

export interface AgentVersionInfo {
  agent_version: string;
  agent_name: string;
  status: string;
  changelog: string;
}

export interface ScenarioExecutionResult {
  scenario_id: string;
  title: string;
  agent_version: string;
  property_id: string;
  lead_id: string;
  call_id: string;
  passed: boolean;
  checks: string[];
  failures: string[];
  outcome: string;
  fit_assessment: string;
  do_not_call: boolean;
  summary: string;
  actions: ActionResultItem[];
  guardrail_events: string[];
  transcript: TranscriptTurn[];
}

export interface SimulationReport {
  agent_version: string;
  total: number;
  passed: number;
  failed: number;
  pass_rate: number;
  executed_at: string;
  results: ScenarioExecutionResult[];
}

export interface ConsentEventSchema {
  event_id: string;
  lead_id: string;
  event_type: string;
  allowed: boolean;
  reason: string;
  status: string;
  created_at: string;
}

export interface ActionAuditSchema {
  action_id: string;
  idempotency_key: string;
  lead_id: string;
  action_type: string;
  result_status: string;
  provider_reference: string | null;
  error_details: string | null;
  created_at: string;
}
