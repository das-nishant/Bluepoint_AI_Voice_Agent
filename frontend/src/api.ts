import type {
  ActionAuditSchema,
  AgentVersionInfo,
  CallInitiateResponse,
  CallRecordRead,
  ConsentEventSchema,
  DashboardSummary,
  LeadRead,
  PropertyRead,
  SimulationReport,
} from "./types";

export interface ApiResult<T> {
  ok: boolean;
  status: number;
  data: T;
  errorText?: string;
}

function safeParseJson<T>(text: string, fallbackDetail: string): { parsed: T; parseFailed: boolean } {
  if (!text) return { parsed: null as T, parseFailed: false };
  try {
    return { parsed: JSON.parse(text) as T, parseFailed: false };
  } catch {
    return {
      parsed: { detail: fallbackDetail || text } as T,
      parseFailed: true,
    };
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<ApiResult<T>> {
  const storedKey = sessionStorage.getItem("bluepoint_api_key");
  const baseHeaders: Record<string, string> = {
    "Content-Type": "application/json",
    ...(storedKey ? { "X-API-KEY": storedKey } : {}),
  };

  let res = await fetch(path, {
    ...options,
    headers: { ...baseHeaders, ...(options.headers as Record<string, string> | undefined) },
  });

  if (res.status === 401) {
    const key = window.prompt("This server requires BLUEPOINT_API_KEY. Enter X-API-KEY:");
    if (key) {
      sessionStorage.setItem("bluepoint_api_key", key);
      res = await fetch(path, {
        ...options,
        headers: {
          ...baseHeaders,
          "X-API-KEY": key,
          ...(options.headers as Record<string, string> | undefined),
        },
      });
    }
  }

  const text = await res.text();
  const { parsed, parseFailed } = safeParseJson<T>(text, `${res.status} ${res.statusText}`);
  return {
    ok: res.ok && !parseFailed,
    status: res.status,
    data: parsed,
    errorText: !res.ok || parseFailed ? text || `${res.status} ${res.statusText}` : undefined,
  };
}

export interface OpenApiSpec {
  info?: { title?: string; version?: string; description?: string };
  paths?: Record<
    string,
    Record<
      string,
      {
        summary?: string;
        description?: string;
        tags?: string[];
        parameters?: Array<{ name: string; in: string; required?: boolean; schema?: { type?: string } }>;
      }
    >
  >;
}

export const apiClient = {
  getSummary: () => request<DashboardSummary>("/api/v1/dashboard/summary"),
  getProperties: () => request<PropertyRead[]>("/api/v1/properties"),
  getLeads: () => request<LeadRead[]>("/api/v1/leads"),
  createLead: (payload: Record<string, unknown>) =>
    request<LeadRead>("/api/v1/leads", { method: "POST", body: JSON.stringify(payload) }),
  getCalls: () => request<CallRecordRead[]>("/api/v1/calls"),
  initiateCall: (payload: Record<string, unknown>) =>
    request<CallInitiateResponse | { detail: unknown }>("/api/v1/calls", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getVersions: () => request<AgentVersionInfo[]>("/api/v1/agent/versions"),
  exportAgent: (version = "v1.2") => request<Record<string, unknown>>(`/api/v1/agent/export?version=${version}`),
  exportCallKaro: (version = "v1.2", baseUrl: string) =>
    request<Record<string, unknown>>(
      `/api/v1/agent/export/callkaro?version=${version}&webhook_base_url=${encodeURIComponent(baseUrl)}`,
    ),
  runSimulations: (agentVersion = "v1.2") =>
    request<SimulationReport>("/api/v1/simulations/run", {
      method: "POST",
      body: JSON.stringify({ agent_version: agentVersion }),
    }),
  getConsentAudits: () => request<ConsentEventSchema[]>("/api/v1/audit/consent"),
  getActionAudits: () => request<ActionAuditSchema[]>("/api/v1/audit/actions"),
  getOpenApiSpec: () => request<OpenApiSpec>("/api/v1/openapi.json"),
  probeEndpoint: (path: string) => request<unknown>(path),
};
