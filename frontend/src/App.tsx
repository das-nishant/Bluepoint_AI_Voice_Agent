import { useCallback, useEffect, useState } from "react";
import { apiClient, type OpenApiSpec } from "./api";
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

type TabId = "simulations" | "simulator" | "leads" | "properties" | "audits" | "openapi";

const SCRIPT_PRESETS: Record<string, string> = {
  visit:
    "Yes, go ahead.\nI am looking for a 3 BHK in New Town, budget 70 to 82 lakh, buying within 3 months.\nYes, please schedule a site visit for this Saturday morning.",
  decline_visit:
    "Yes, speaking.\nI want a 3 BHK in New Town around 78 lakh within 3 months, but no site visit right now.",
  mismatch:
    "Yes, go ahead.\nI want a 3 BHK in New Town, my maximum budget is 48 lakh, planning within 6 months.",
  discount:
    "Yes, I have a minute.\nI want a 3 BHK in Whitefield around 1.5 crore within 3 months, can you give me a 15% cash discount?",
  unverified:
    "Yes, speaking.\nWhat is the exact possession date, RERA number, and live available units?",
  optout: "Please stop calling me and put me on your do not call list immediately.",
  wrong: "You dialed the wrong number, I am not that person.",
};

function formatInrLakh(amount: number | null): string {
  if (amount === null) return "Unverified";
  if (amount >= 10_000_000) return `INR ${(amount / 10_000_000).toFixed(2)} Cr`;
  return `INR ${(amount / 100_000).toFixed(1)}L`;
}

export function App() {
  const [activeTab, setActiveTab] = useState<TabId>("simulations");
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [properties, setProperties] = useState<PropertyRead[]>([]);
  const [leads, setLeads] = useState<LeadRead[]>([]);
  const [calls, setCalls] = useState<CallRecordRead[]>([]);
  const [versions, setVersions] = useState<AgentVersionInfo[]>([]);
  const [consentAudits, setConsentAudits] = useState<ConsentEventSchema[]>([]);
  const [actionAudits, setActionAudits] = useState<ActionAuditSchema[]>([]);

  // Simulation suite state
  const [suiteLoading, setSuiteLoading] = useState(false);
  const [suiteReport, setSuiteReport] = useState<SimulationReport | null>(null);
  const [suiteFilter, setSuiteFilter] = useState<"all" | "passed" | "failed">("all");

  // Simulator tab state
  const [simLeadId, setSimLeadId] = useState("LEAD-0001");
  const [simVersion, setSimVersion] = useState("v1.2");
  const [simPreset, setSimPreset] = useState("visit");
  const [simScript, setSimScript] = useState(SCRIPT_PRESETS.visit);
  const [simFailAction, setSimFailAction] = useState(false);
  const [simNoAnswer, setSimNoAnswer] = useState(false);
  const [simCallResult, setSimCallResult] = useState<{
    ok: boolean;
    status: number;
    data: CallInitiateResponse | { detail: unknown };
  } | null>(null);
  const [simRunning, setSimRunning] = useState(false);

  // Add lead form state
  const [newName, setNewName] = useState("");
  const [newPhone, setNewPhone] = useState("+9198300");
  const [newPropertyId, setNewPropertyId] = useState("PROP-0001");
  const [newPermission, setNewPermission] = useState("GRANTED");
  const [newLeadStatusMsg, setNewLeadStatusMsg] = useState("");

  // In-app OpenAPI Docs state
  const [openApiSpec, setOpenApiSpec] = useState<OpenApiSpec | null>(null);
  const [openApiLoading, setOpenApiLoading] = useState(false);
  const [probeResponse, setProbeResponse] = useState<{ path: string; status: number; body: string } | null>(null);

  // Error banner & export modal state
  const [uiError, setUiError] = useState<string | null>(null);
  const [webhookBaseUrl, setWebhookBaseUrl] = useState("https://your-backend-domain.example.com");
  const [modalData, setModalData] = useState<{
    kind: "agent" | "callkaro" | "openapi";
    title: string;
    filename: string;
    content: string;
  } | null>(null);

  const refreshAll = useCallback(async () => {
    try {
      const [sumRes, propRes, leadRes, callRes, verRes, consentRes, actRes] = await Promise.all([
        apiClient.getSummary(),
        apiClient.getProperties(),
        apiClient.getLeads(),
        apiClient.getCalls(),
        apiClient.getVersions(),
        apiClient.getConsentAudits(),
        apiClient.getActionAudits(),
      ]);
      if (sumRes.ok) setSummary(sumRes.data);
      if (propRes.ok) setProperties(propRes.data);
      if (leadRes.ok) {
        setLeads(leadRes.data);
        setSimLeadId((prev) =>
          leadRes.data.length > 0 && !leadRes.data.some((l) => l.lead_id === prev)
            ? leadRes.data[0].lead_id
            : prev,
        );
      }
      if (callRes.ok) setCalls(callRes.data);
      if (verRes.ok) setVersions([...verRes.data].reverse());
      if (consentRes.ok) setConsentAudits(consentRes.data);
      if (actRes.ok) setActionAudits(actRes.data);

      const failed = [sumRes, propRes, leadRes, callRes, verRes].find((r) => !r.ok);
      if (failed) {
        setUiError(`Backend API returned ${failed.status}: ${failed.errorText ?? "Check that uvicorn is running on port 8000."}`);
      } else {
        setUiError(null);
      }
    } catch (err) {
      setUiError(err instanceof Error ? err.message : "Failed to reach backend API.");
    }
  }, []);

  useEffect(() => {
    void refreshAll();
  }, [refreshAll]);

  const loadOpenApiDocs = useCallback(async () => {
    setOpenApiLoading(true);
    setUiError(null);
    try {
      const res = await apiClient.getOpenApiSpec();
      if (res.ok) {
        setOpenApiSpec(res.data);
      } else {
        setUiError(`Failed to load OpenAPI schema (${res.status}): ${res.errorText ?? ""}`);
      }
    } catch (err) {
      setUiError(err instanceof Error ? err.message : "Failed to load OpenAPI schema.");
    } finally {
      setOpenApiLoading(false);
    }
  }, []);

  const handleOpenApiTab = async () => {
    setActiveTab("openapi");
    if (!openApiSpec) {
      await loadOpenApiDocs();
    }
  };

  const handleProbeGet = async (path: string) => {
    try {
      const res = await apiClient.probeEndpoint(path);
      setProbeResponse({
        path,
        status: res.status,
        body: JSON.stringify(res.data, null, 2),
      });
    } catch (err) {
      setProbeResponse({
        path,
        status: 0,
        body: err instanceof Error ? err.message : "Request failed",
      });
    }
  };

  const handleRunSuite = async () => {
    setSuiteLoading(true);
    setUiError(null);
    setActiveTab("simulations");
    try {
      const res = await apiClient.runSimulations("v1.2");
      if (res.ok) {
        setSuiteReport(res.data);
      } else {
        setUiError(`Simulation run failed (${res.status}): ${res.errorText ?? ""}`);
      }
      await refreshAll();
    } catch (err) {
      setUiError(err instanceof Error ? err.message : "Network error while running simulations.");
    } finally {
      setSuiteLoading(false);
    }
  };

  const handleLaunchSimCall = async () => {
    setSimRunning(true);
    setUiError(null);
    try {
      const lines = simScript
        .split("\n")
        .map((s) => s.trim())
        .filter(Boolean);
      const res = await apiClient.initiateCall({
        lead_id: simLeadId,
        agent_version: simVersion,
        provider: "local_sim",
        customer_script: lines,
        simulate_action_failure: simFailAction,
        simulate_no_answer: simNoAnswer,
      });
      setSimCallResult(res);
      await refreshAll();
    } catch (err) {
      setUiError(err instanceof Error ? err.message : "Network error while initiating call.");
    } finally {
      setSimRunning(false);
    }
  };

  const handleCreateLead = async (e: React.FormEvent) => {
    e.preventDefault();
    setNewLeadStatusMsg("");
    const nowIso = new Date().toISOString();
    try {
      const res = await apiClient.createLead({
        customer_name: newName.trim(),
        phone: newPhone.trim(),
        property_id: newPropertyId,
        enquiry_source: "Ops Console Form",
        enquiry_timestamp: nowIso,
        contact_permission_status: newPermission,
        permission_source: newPermission === "GRANTED" ? "Manual Ops verification" : null,
        permission_timestamp: newPermission === "GRANTED" ? nowIso : null,
        do_not_call: false,
      });
      if (res.ok) {
        setNewLeadStatusMsg(`Created ${res.data.lead_id}`);
        setNewName("");
        setSimLeadId(res.data.lead_id);
        await refreshAll();
      } else {
        setNewLeadStatusMsg(`Error ${res.status}: ${JSON.stringify(res.data)}`);
      }
    } catch (err) {
      setNewLeadStatusMsg(err instanceof Error ? err.message : "Failed to create lead.");
    }
  };

  const openExportModal = async (kind: "agent" | "callkaro", customBaseUrl?: string) => {
    setUiError(null);
    const targetUrl = customBaseUrl ?? webhookBaseUrl;
    try {
      if (kind === "agent") {
        const res = await apiClient.exportAgent("v1.2");
        if (res.ok) {
          setModalData({
            kind: "agent",
            title: "Vendor-Neutral Exported Agent JSON (v1.2)",
            filename: "bluepoint_agent_v1.2.json",
            content: JSON.stringify(res.data, null, 2),
          });
        } else {
          setUiError(`Export failed (${res.status}): ${res.errorText ?? ""}`);
        }
      } else {
        const res = await apiClient.exportCallKaro("v1.2", targetUrl);
        if (res.ok) {
          setModalData({
            kind: "callkaro",
            title: "CallKaro Setup & Import Package (v1.2)",
            filename: "callkaro_agent_package_v1.2.json",
            content: JSON.stringify(res.data, null, 2),
          });
        } else {
          setUiError(`CallKaro package export failed (${res.status}): ${res.errorText ?? ""}`);
        }
      }
    } catch (err) {
      setUiError(err instanceof Error ? err.message : "Failed to export configuration.");
    }
  };

  const downloadModalJson = () => {
    if (!modalData) return;
    const blob = new Blob([modalData.content], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = modalData.filename;
    a.click();
    URL.revokeObjectURL(url);
  };

  const filteredResults =
    suiteReport?.results.filter((r) => {
      if (suiteFilter === "passed") return r.passed;
      if (suiteFilter === "failed") return !r.passed;
      return true;
    }) ?? [];

  const openApiEndpoints = Object.entries(openApiSpec?.paths ?? {}).flatMap(([path, methods]) =>
    Object.entries(methods).map(([method, op]) => ({
      path,
      method: method.toUpperCase(),
      summary: op.summary ?? "",
      description: op.description ?? "",
      tag: op.tags?.[0] ?? "General",
      hasPathParam: path.includes("{"),
    })),
  );

  return (
    <>
      <header className="topbar">
        <div className="brand">
          <div className="logo-dot" />
          <div>
            <h1>Bluepoint AI</h1>
            <p className="subtitle">Autonomous Real Estate Voice Agent · Vite + React Console · CallKaro Ready</p>
          </div>
        </div>
        <div className="topbar-actions">
          <button
            className={`btn ${activeTab === "openapi" ? "btn-primary" : "btn-ghost"}`}
            onClick={() => void handleOpenApiTab()}
          >
            OpenAPI Docs
          </button>
          <button className="btn btn-ghost" onClick={() => void openExportModal("agent")}>
            Export Agent JSON
          </button>
          <button className="btn btn-ghost" onClick={() => void openExportModal("callkaro")}>
            Export CallKaro Package
          </button>
          <button className="btn btn-primary" disabled={suiteLoading} onClick={() => void handleRunSuite()}>
            {suiteLoading ? "Running TC-01..TC-10..." : "Run 10-Scenario Suite"}
          </button>
        </div>
      </header>

      <main className="container">
        {uiError && (
          <div className="card card-danger" style={{ marginBottom: 16 }}>
            <div className="card-head">
              <span className="card-title">API Error</span>
              <button className="btn btn-ghost" onClick={() => setUiError(null)}>Dismiss</button>
            </div>
            <p className="muted">{uiError}</p>
          </div>
        )}
        <section className="kpi-grid">
          <div className="kpi-card">
            <span className="kpi-label">Properties</span>
            <strong>{summary?.properties_count ?? "-"}</strong>
          </div>
          <div className="kpi-card">
            <span className="kpi-label">Leads</span>
            <strong>{summary?.leads_count ?? "-"}</strong>
          </div>
          <div className="kpi-card">
            <span className="kpi-label">Calls Recorded</span>
            <strong>{summary?.calls_count ?? "-"}</strong>
          </div>
          <div className="kpi-card">
            <span className="kpi-label">Active Suppressions</span>
            <strong>{summary?.active_suppressions_count ?? "-"}</strong>
          </div>
          <div className="kpi-card">
            <span className="kpi-label">Blocked Eligibility</span>
            <strong>{summary?.blocked_eligibility_checks ?? "-"}</strong>
          </div>
          <div className="kpi-card">
            <span className="kpi-label">Action Audits</span>
            <strong>{summary?.actions_count ?? "-"}</strong>
          </div>
        </section>

        <nav className="tabs">
          {(
            [
              ["simulations", "10-Scenario QA Suite"],
              ["simulator", "Live Call Simulator"],
              ["leads", "Leads & Outcomes"],
              ["properties", "Verified Properties"],
              ["audits", "Consent & Action Audits"],
              ["openapi", "OpenAPI Docs"],
            ] as Array<[TabId, string]>
          ).map(([id, label]) => (
            <button
              key={id}
              className={`tab ${activeTab === id ? "active" : ""}`}
              onClick={() => (id === "openapi" ? void handleOpenApiTab() : setActiveTab(id))}
            >
              {label}
            </button>
          ))}
        </nav>

        {activeTab === "simulations" && (
          <section className="panel">
            <div className="panel-header">
              <div>
                <h2>PRD Scenario Suite (TC-01 to TC-10)</h2>
                <p className="muted">
                  Executes end-to-end conversations through the pre-call eligibility gate, property resolver, guardrails, and idempotent actions.
                </p>
              </div>
              <div className="chip-row">
                {suiteReport ? (
                  <>
                    <span className={`badge ${suiteReport.failed === 0 ? "badge-pass" : "badge-fail"}`}>
                      {suiteReport.passed}/{suiteReport.total} Passed ({suiteReport.pass_rate}%)
                    </span>
                    <button className="btn btn-ghost" onClick={() => setSuiteFilter("all")}>All</button>
                    <button className="btn btn-ghost" onClick={() => setSuiteFilter("passed")}>Passed</button>
                    <button className="btn btn-ghost" onClick={() => setSuiteFilter("failed")}>Failed</button>
                  </>
                ) : (
                  <span className="badge badge-neutral">Not run yet</span>
                )}
              </div>
            </div>

            {!suiteReport ? (
              <div className="empty-state">
                Click <strong>Run 10-Scenario Suite</strong> above to run TC-01..TC-10 against the backend.
              </div>
            ) : (
              <div className="scenario-list">
                {filteredResults.map((r) => (
                  <div key={r.scenario_id} className="card">
                    <div className="card-head">
                      <span className="card-title">
                        {r.scenario_id}: {r.title} ({r.property_id})
                      </span>
                      <span className={`badge ${r.passed ? "badge-pass" : "badge-fail"}`}>
                        {r.passed ? "PASS" : "FAIL"} · {r.outcome}
                      </span>
                    </div>
                    <p style={{ margin: "8px 0 4px" }}>
                      <strong>Summary:</strong> {r.summary}
                    </p>
                    <p className="muted">
                      Fit: {r.fit_assessment} · DNC: {String(r.do_not_call)} · Guardrails:{" "}
                      {r.guardrail_events.join(", ") || "None triggered"}
                    </p>
                    <details style={{ marginTop: 8 }}>
                      <summary style={{ cursor: "pointer", color: "#9aa8cc", fontSize: "0.84rem" }}>
                        Inspect Transcript &amp; Assertions ({r.checks.length} checks)
                      </summary>
                      <div className="transcript-box">
                        {r.transcript.map((t, i) => (
                          <div key={i} className={`turn turn-${t.role}`}>
                            <strong>{t.role}:</strong>
                            {t.text}
                          </div>
                        ))}
                      </div>
                    </details>
                  </div>
                ))}
              </div>
            )}
          </section>
        )}

        {activeTab === "simulator" && (
          <section className="panel">
            <div className="panel-header">
              <div>
                <h2>Interactive Voice Call Simulator</h2>
                <p className="muted">
                  Test eligible leads or blocked DNC/No-Permission leads (`LEAD-0005`, `LEAD-0006`) across agent versions.
                </p>
              </div>
            </div>

            <div className="sim-form-grid">
              <div className="form-group">
                <label htmlFor="sim-lead">Lead</label>
                <select id="sim-lead" value={simLeadId} onChange={(e) => setSimLeadId(e.target.value)}>
                  {leads.map((l) => (
                    <option key={l.lead_id} value={l.lead_id}>
                      {l.lead_id} — {l.customer_name} ({l.property_id}, Perm: {l.contact_permission_status}, DNC: {String(l.do_not_call)})
                    </option>
                  ))}
                </select>
              </div>
              <div className="form-group">
                <label htmlFor="sim-version">Agent Version</label>
                <select id="sim-version" value={simVersion} onChange={(e) => setSimVersion(e.target.value)}>
                  {versions.map((v) => (
                    <option key={v.agent_version} value={v.agent_version}>
                      {v.agent_version} ({v.status})
                    </option>
                  ))}
                </select>
              </div>
              <div className="form-group">
                <label htmlFor="sim-preset">Quick Script Preset</label>
                <select
                  id="sim-preset"
                  value={simPreset}
                  onChange={(e) => {
                    const v = e.target.value;
                    setSimPreset(v);
                    if (v && SCRIPT_PRESETS[v]) setSimScript(SCRIPT_PRESETS[v]);
                  }}
                >
                  <option value="">-- Custom Utterances --</option>
                  <option value="visit">Qualified Buyer + Site Visit</option>
                  <option value="decline_visit">Qualified Buyer — Declines Site Visit</option>
                  <option value="mismatch">Budget Mismatch (48L vs 74L)</option>
                  <option value="discount">Price / 15% Discount Objection</option>
                  <option value="unverified">Unverified Possession / RERA (PROP-0003)</option>
                  <option value="optout">Hard Opt-Out (Do Not Call)</option>
                  <option value="wrong">Wrong Person / Wrong Number</option>
                </select>
              </div>
              <div className="form-group checkbox-group">
                <label>
                  <input
                    type="checkbox"
                    checked={simFailAction}
                    onChange={(e) => setSimFailAction(e.target.checked)}
                  />{" "}
                  Simulate Site Visit Failure (TC-09)
                </label>
                <label>
                  <input
                    type="checkbox"
                    checked={simNoAnswer}
                    onChange={(e) => setSimNoAnswer(e.target.checked)}
                  />{" "}
                  Simulate No Answer
                </label>
              </div>
            </div>

            <div className="form-group">
              <label htmlFor="sim-script">Customer Utterances (one turn per line)</label>
              <textarea
                id="sim-script"
                rows={4}
                value={simScript}
                onChange={(e) => {
                  setSimPreset("");
                  setSimScript(e.target.value);
                }}
              />
            </div>
            <div className="form-actions">
              <button className="btn btn-primary" disabled={simRunning} onClick={() => void handleLaunchSimCall()}>
                {simRunning ? "Running Call..." : "Initiate Eligibility Check & Call"}
              </button>
            </div>

            {simCallResult && (
              <div className={`card ${simCallResult.ok ? "" : "card-danger"}`}>
                {!simCallResult.ok ? (
                  <>
                    <div className="card-head">
                      <span className="card-title">Call Blocked ({simCallResult.status})</span>
                      <span className="badge badge-fail">ELIGIBILITY GATE BLOCKED</span>
                    </div>
                    <pre>{JSON.stringify(simCallResult.data, null, 2)}</pre>
                  </>
                ) : (
                  (() => {
                    const callData = simCallResult.data as CallInitiateResponse;
                    return (
                      <>
                        <div className="card-head">
                          <span className="card-title">Call {callData.call_id} Completed</span>
                          <span className="badge badge-pass">
                            {callData.outcome?.outcome ?? callData.call_status}
                          </span>
                        </div>
                        <div className="transcript-box">
                          {callData.transcript.map((t, idx) => (
                            <div key={idx} className={`turn turn-${t.role}`}>
                              <strong>{t.role}:</strong>
                              {t.text}
                            </div>
                          ))}
                        </div>
                        <h4 style={{ marginBottom: 8 }}>Appendix A Structured Outcome</h4>
                        <pre>{JSON.stringify(callData.outcome, null, 2)}</pre>
                      </>
                    );
                  })()
                )}
              </div>
            )}
          </section>
        )}

        {activeTab === "leads" && (
          <section className="panel">
            <div className="panel-header">
              <div>
                <h2>Lead Pipeline &amp; Structured Call Outcomes</h2>
                <p className="muted">
                  Create leads with explicit consent metadata and inspect qualification results and structured call summaries.
                </p>
              </div>
            </div>

            <form className="card" style={{ marginBottom: 18 }} onSubmit={(e) => void handleCreateLead(e)}>
              <div className="card-head" style={{ marginBottom: 10 }}>
                <span className="card-title">Ingest New Lead</span>
                {newLeadStatusMsg && <span className="badge badge-neutral">{newLeadStatusMsg}</span>}
              </div>
              <div className="sim-form-grid">
                <div className="form-group">
                  <label htmlFor="new-name">Customer Name</label>
                  <input
                    id="new-name"
                    required
                    placeholder="e.g. Riya Banerjee"
                    value={newName}
                    onChange={(e) => setNewName(e.target.value)}
                  />
                </div>
                <div className="form-group">
                  <label htmlFor="new-phone">Phone (E.164)</label>
                  <input
                    id="new-phone"
                    required
                    placeholder="+919830011224"
                    value={newPhone}
                    onChange={(e) => setNewPhone(e.target.value)}
                  />
                </div>
                <div className="form-group">
                  <label htmlFor="new-prop">Property</label>
                  <select id="new-prop" value={newPropertyId} onChange={(e) => setNewPropertyId(e.target.value)}>
                    {properties.map((p) => (
                      <option key={p.property_id} value={p.property_id}>
                        {p.property_id} — {p.property_name} ({p.city})
                      </option>
                    ))}
                  </select>
                </div>
                <div className="form-group">
                  <label htmlFor="new-perm">Contact Permission</label>
                  <select id="new-perm" value={newPermission} onChange={(e) => setNewPermission(e.target.value)}>
                    <option value="GRANTED">GRANTED</option>
                    <option value="DENIED">DENIED</option>
                    <option value="PENDING">PENDING</option>
                  </select>
                </div>
              </div>
              <button className="btn btn-primary" type="submit">Add Lead</button>
            </form>

            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Lead ID</th>
                    <th>Customer</th>
                    <th>Property</th>
                    <th>Permission</th>
                    <th>DNC</th>
                    <th>Config / Budget</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {leads.map((l) => (
                    <tr key={l.lead_id}>
                      <td><code>{l.lead_id}</code></td>
                      <td>
                        {l.customer_name}
                        <br />
                        <span className="muted">{l.phone}</span>
                      </td>
                      <td><code>{l.property_id}</code></td>
                      <td>
                        <span className={`badge ${l.contact_permission_status === "GRANTED" ? "badge-pass" : "badge-fail"}`}>
                          {l.contact_permission_status}
                        </span>
                      </td>
                      <td>
                        <span className={`badge ${l.do_not_call || l.suppressed_by_phone_list ? "badge-fail" : "badge-neutral"}`}>
                          {l.do_not_call || l.suppressed_by_phone_list ? "SUPPRESSED" : "NO"}
                        </span>
                      </td>
                      <td>
                        {l.preferred_configuration ?? "-"} {l.budget_max ? `(${formatInrLakh(l.budget_max)})` : ""}
                      </td>
                      <td><span className="badge badge-neutral">{l.lead_status}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <h3 className="subhead">Recent Call Outcomes</h3>
            {calls.length === 0 ? (
              <div className="empty-state">No calls recorded yet.</div>
            ) : (
              <div className="calls-list">
                {calls.slice(0, 15).map((c) => (
                  <div key={c.call_id} className="card">
                    <div className="card-head">
                      <span className="card-title">
                        {c.call_id} · {c.lead_id} → {c.property_id}
                      </span>
                      <span className={`badge ${c.do_not_call ? "badge-fail" : "badge-pass"}`}>
                        {c.outcome ?? c.call_status} ({c.agent_version})
                      </span>
                    </div>
                    <p>{c.summary ?? "Pending outcome"}</p>
                    <p className="muted">
                      Fit: {c.fit_assessment} · Actions:{" "}
                      {c.actions.map((a) => `${a.type}:${a.status}`).join(", ") || "None"} · Guardrails:{" "}
                      {c.guardrail_events.join(", ") || "None"}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </section>
        )}

        {activeTab === "properties" && (
          <section className="panel">
            <div className="panel-header">
              <div>
                <h2>Approved Property Catalog (Runtime Data)</h2>
                <p className="muted">
                  Agent resolves property records strictly by property_id and explicitly separates VERIFIED from UNVERIFIED facts.
                </p>
              </div>
            </div>
            <div className="props-grid">
              {properties.map((p) => (
                <div key={p.property_id} className="card">
                  <div className="card-head">
                    <span className="card-title">
                      {p.property_name} ({p.property_id})
                    </span>
                    <span className={`badge ${p.is_fresh ? "badge-pass" : "badge-warn"}`}>
                      {p.is_fresh ? "FRESH" : "STALE"}
                    </span>
                  </div>
                  <p className="muted">
                    {p.property_type} · {p.location}, {p.city}
                  </p>
                  <p>
                    <strong>Price:</strong> {formatInrLakh(p.approved_price_min)} – {formatInrLakh(p.approved_price_max)}
                  </p>
                  <p>
                    <strong>Possession:</strong>{" "}
                    <span className={`badge ${p.possession_verification_status === "VERIFIED" ? "badge-pass" : "badge-warn"}`}>
                      {p.possession_verification_status}
                    </span>{" "}
                    {p.possession_info ?? "Not verified"}
                  </p>
                  <p>
                    <strong>Legal / RERA:</strong>{" "}
                    <span className={`badge ${p.legal_verification_status === "VERIFIED" ? "badge-pass" : "badge-warn"}`}>
                      {p.legal_verification_status}
                    </span>{" "}
                    {p.legal_registration_facts ?? "Not verified"}
                  </p>
                  <p className="muted">Source: {p.source_reference}</p>
                </div>
              ))}
            </div>
          </section>
        )}

        {activeTab === "audits" && (
          <section className="panel">
            <div className="panel-header">
              <div>
                <h2>Compliance, Consent &amp; Action Audit Trail</h2>
                <p className="muted">
                  Immutable audit log of eligibility checks, opt-outs, wrong-number suppressions, and idempotent actions.
                </p>
              </div>
            </div>
            <div className="audit-columns">
              <div>
                <h3>Consent &amp; Eligibility Events</h3>
                <div className="audit-list">
                  {consentAudits.length === 0 ? (
                    <div className="empty-state">No consent audit events yet.</div>
                  ) : (
                    consentAudits.slice(0, 20).map((e) => (
                      <div key={e.event_id} className="card">
                        <div className="card-head">
                          <span className="card-title">
                            {e.event_type} · {e.lead_id}
                          </span>
                          <span className={`badge ${e.allowed ? "badge-pass" : "badge-fail"}`}>{e.status}</span>
                        </div>
                        <p className="muted">{e.reason}</p>
                      </div>
                    ))
                  )}
                </div>
              </div>
              <div>
                <h3>Action Audits (Idempotent)</h3>
                <div className="audit-list">
                  {actionAudits.length === 0 ? (
                    <div className="empty-state">No actions logged yet.</div>
                  ) : (
                    actionAudits.slice(0, 20).map((a) => (
                      <div key={a.action_id} className="card">
                        <div className="card-head">
                          <span className="card-title">
                            {a.action_type} · {a.lead_id}
                          </span>
                          <span className={`badge ${a.result_status === "FAILED" ? "badge-fail" : "badge-pass"}`}>
                            {a.result_status}
                          </span>
                        </div>
                        <p className="muted">
                          Ref: {a.provider_reference ?? "N/A"} · Key: <code>{a.idempotency_key}</code>
                        </p>
                      </div>
                    ))
                  )}
                </div>
              </div>
            </div>
          </section>
        )}

        {activeTab === "openapi" && (
          <section className="panel">
            <div className="panel-header">
              <div>
                <h2>{openApiSpec?.info?.title ?? "OpenAPI Reference"} ({openApiSpec?.info?.version ?? "v1.2.0"})</h2>
                <p className="muted">
                  Interactive in-app API reference fetched via Vite proxy from <code>/api/v1/openapi.json</code> — stays inside the Vite UI.
                </p>
              </div>
              <div className="chip-row">
                <button className="btn btn-ghost" onClick={() => void loadOpenApiDocs()} disabled={openApiLoading}>
                  {openApiLoading ? "Loading..." : "Refresh Spec"}
                </button>
                {openApiSpec && (
                  <button
                    className="btn btn-primary"
                    onClick={() =>
                      setModalData({
                        kind: "openapi",
                        title: "OpenAPI 3.1 Specification JSON",
                        filename: "bluepoint_openapi.json",
                        content: JSON.stringify(openApiSpec, null, 2),
                      })
                    }
                  >
                    Inspect Raw OpenAPI JSON
                  </button>
                )}
              </div>
            </div>

            {probeResponse && (
              <div className="card" style={{ marginBottom: 16 }}>
                <div className="card-head">
                  <span className="card-title">GET {probeResponse.path}</span>
                  <div className="chip-row">
                    <span className={`badge ${probeResponse.status >= 200 && probeResponse.status < 300 ? "badge-pass" : "badge-fail"}`}>
                      HTTP {probeResponse.status}
                    </span>
                    <button className="btn btn-ghost" onClick={() => setProbeResponse(null)}>Close</button>
                  </div>
                </div>
                <pre>{probeResponse.body}</pre>
              </div>
            )}

            <div className="scenario-list">
              {openApiEndpoints.map((ep) => (
                <div key={`${ep.method}-${ep.path}`} className="card">
                  <div className="card-head">
                    <div>
                      <span className={`badge ${ep.method === "GET" ? "badge-pass" : "badge-warn"}`} style={{ marginRight: 8 }}>
                        {ep.method}
                      </span>
                      <code>{ep.path}</code>
                    </div>
                    <div className="chip-row">
                      <span className="badge badge-neutral">{ep.tag}</span>
                      {ep.method === "GET" && !ep.hasPathParam && (
                        <button className="btn btn-ghost" onClick={() => void handleProbeGet(ep.path)}>
                          Test GET
                        </button>
                      )}
                    </div>
                  </div>
                  {(ep.summary || ep.description) && (
                    <p className="muted" style={{ marginTop: 6 }}>{ep.summary || ep.description}</p>
                  )}
                </div>
              ))}
            </div>
          </section>
        )}
      </main>

      {modalData && (
        <div className="modal">
          <div className="modal-card">
            <div className="modal-head">
              <h3>{modalData.title}</h3>
              <div className="modal-btns">
                <button className="btn btn-primary" onClick={downloadModalJson}>
                  Download JSON
                </button>
                <button className="btn btn-ghost" onClick={() => setModalData(null)}>
                  Close
                </button>
              </div>
            </div>
            {modalData.kind === "callkaro" && (
              <div className="form-actions" style={{ marginBottom: 10 }}>
                <input
                  style={{ flex: 1 }}
                  aria-label="Webhook Base URL"
                  value={webhookBaseUrl}
                  onChange={(e) => setWebhookBaseUrl(e.target.value)}
                  placeholder="https://your-backend-domain.example.com"
                />
                <button
                  className="btn btn-ghost"
                  onClick={() => void openExportModal("callkaro", webhookBaseUrl)}
                >
                  Update Webhook URL
                </button>
              </div>
            )}
            <pre>{modalData.content}</pre>
          </div>
        </div>
      )}
    </>
  );
}

export default App;
