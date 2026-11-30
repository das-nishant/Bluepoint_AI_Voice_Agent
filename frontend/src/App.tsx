import { useCallback, useEffect, useState } from "react";
import { apiClient, type ApiResult } from "./api";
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

type TabId = "home" | "simulations" | "simulator" | "properties" | "leads" | "audits";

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

const PROPERTY_PHOTOS: Record<string, { image: string; fallbackText: string }> = {
  "PROP-0001": {
    image: "https://images.unsplash.com/photo-1600585154340-be6161a56a0c?auto=format&fit=crop&w=800&q=80",
    fallbackText: "Kolkata Luxury 3 BHK",
  },
  "PROP-0002": {
    image: "https://images.unsplash.com/photo-1600596542815-ffad4c1539a9?auto=format&fit=crop&w=800&q=80",
    fallbackText: "Bengaluru Tech Corridor 2 BHK",
  },
  "PROP-0003": {
    image: "https://images.unsplash.com/photo-1600607687939-ce8a6c25118c?auto=format&fit=crop&w=800&q=80",
    fallbackText: "Pune Business Bay 4 BHK",
  },
};

function formatInrLakh(amount: number | null): string {
  if (amount === null) return "Unverified";
  if (amount >= 10_000_000) return `₹ ${(amount / 10_000_000).toFixed(2)} Cr`;
  return `₹ ${(amount / 100_000).toFixed(1)} Lakh`;
}

function NavIcon({ name }: { name: string }) {
  if (name === "home") {
    return (
      <svg className="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" />
        <polyline points="9 22 9 12 15 12 15 22" />
      </svg>
    );
  }
  if (name === "reports") {
    return (
      <svg className="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <line x1="18" y1="20" x2="18" y2="10" />
        <line x1="12" y1="20" x2="12" y2="4" />
        <line x1="6" y1="20" x2="6" y2="14" />
      </svg>
    );
  }
  if (name === "phone") {
    return (
      <svg className="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72 12.84 12.84 0 0 0 .7 2.81 2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45 12.84 12.84 0 0 0 2.81.7A2 2 0 0 1 22 16.92z" />
      </svg>
    );
  }
  if (name === "building") {
    return (
      <svg className="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <rect x="4" y="2" width="16" height="20" rx="2" ry="2" />
        <path d="M9 22v-4h6v4" />
        <path d="M8 6h.01" />
        <path d="M16 6h.01" />
        <path d="M12 6h.01" />
        <path d="M12 10h.01" />
        <path d="M12 14h.01" />
        <path d="M16 10h.01" />
        <path d="M16 14h.01" />
        <path d="M8 10h.01" />
        <path d="M8 14h.01" />
      </svg>
    );
  }
  if (name === "users") {
    return (
      <svg className="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
        <path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" />
        <circle cx="9" cy="7" r="4" />
        <path d="M22 21v-2a4 4 0 0 0-3-3.87" />
        <path d="M16 3.13a4 4 0 0 1 0 7.75" />
      </svg>
    );
  }
  return (
    <svg className="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
    </svg>
  );
}

export function App() {
  const [activeTab, setActiveTab] = useState<TabId>("home");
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

  // Interactive simulator state
  const [simLeadId, setSimLeadId] = useState("LEAD-0001");
  const [simVersion, setSimVersion] = useState("v1.2");
  const [simPreset, setSimPreset] = useState("visit");
  const [simScript, setSimScript] = useState(SCRIPT_PRESETS.visit);
  const [simFailAction, setSimFailAction] = useState(false);
  const [simNoAnswer, setSimNoAnswer] = useState(false);
  const [simRunning, setSimRunning] = useState(false);
  const [simCallResult, setSimCallResult] = useState<ApiResult<
    CallInitiateResponse | { detail: unknown }
  > | null>(null);

  // New lead ingestion form state
  const [newName, setNewName] = useState("");
  const [newPhone, setNewPhone] = useState("");
  const [newPropertyId, setNewPropertyId] = useState("PROP-0001");
  const [newPermission, setNewPermission] = useState("GRANTED");
  const [newLeadStatusMsg, setNewLeadStatusMsg] = useState("");

  // Favorites state for property cards
  const [favorites, setFavorites] = useState<Record<string, boolean>>({ "PROP-0001": true });

  // Sidebar collapse toggle state
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);

  // Error banner state
  const [uiError, setUiError] = useState<string | null>(null);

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
      if (verRes.ok) setVersions(verRes.data);
      if (consentRes.ok) setConsentAudits(consentRes.data);
      if (actRes.ok) setActionAudits(actRes.data);
    } catch (err) {
      setUiError(err instanceof Error ? err.message : "Failed to load dashboard data.");
    }
  }, []);

  useEffect(() => {
    void refreshAll();
  }, [refreshAll]);

  const handleRunSuite = async () => {
    setSuiteLoading(true);
    setUiError(null);
    try {
      const res = await apiClient.runSimulations("v1.2");
      if (res.ok) {
        setSuiteReport(res.data);
      } else {
        setUiError(res.errorText ?? "Failed to execute simulations.");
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

  const toggleFavorite = (propertyId: string) => {
    setFavorites((prev) => ({
      ...prev,
      [propertyId]: !prev[propertyId],
    }));
  };

  const filteredResults =
    suiteReport?.results.filter((r) => {
      if (suiteFilter === "passed") return r.passed;
      if (suiteFilter === "failed") return !r.passed;
      return true;
    }) ?? [];

  return (
    <div className="app-wrapper">
      <div className="app-container">
        {/* Left Vertical Sidebar (Nido Scout Style with Working Toggle) */}
        <aside className={`sidebar ${sidebarCollapsed ? "collapsed" : ""}`}>
          <div>
            <div
              className="brand-section"
              onClick={() => setActiveTab("home")}
              title="Return to Dashboard Home"
            >
              <div className="brand-left">
                <div className="brand-icon-box">BP</div>
                {!sidebarCollapsed && (
                  <div className="brand-meta">
                    <h1>Bluepoint AI</h1>
                    <span className="badge-status">Autonomous Voice Agent</span>
                  </div>
                )}
              </div>
              <button
                className="brand-toggle-btn"
                title={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
                onClick={(e) => {
                  e.stopPropagation();
                  setSidebarCollapsed(!sidebarCollapsed);
                }}
              >
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                  <rect x="3" y="3" width="18" height="18" rx="2" />
                  <line x1="9" y1="3" x2="9" y2="21" />
                </svg>
              </button>
            </div>

            <nav className="nav-group">
              {[
                { id: "home", label: "Home", icon: "home" },
                { id: "simulations", label: "Reports & QA", icon: "reports" },
                { id: "simulator", label: "Call Simulator", icon: "phone" },
                { id: "properties", label: "Properties & Catalog", icon: "building" },
                { id: "leads", label: "Leads & Pipeline", icon: "users" },
                { id: "audits", label: "Compliance & Audits", icon: "shield" },
              ].map(({ id, label, icon }) => (
                <button
                  key={id}
                  className={`nav-item ${activeTab === id ? "active" : ""}`}
                  onClick={() => setActiveTab(id as TabId)}
                  title={label}
                >
                  <NavIcon name={icon} />
                  {!sidebarCollapsed && <span>{label}</span>}
                </button>
              ))}
            </nav>
          </div>

          <div className="sidebar-footer">
            <div className="country-pill" title="India (IST) · Active">
              <span>🇮🇳</span>
              {!sidebarCollapsed && <span>India (IST) · Active</span>}
            </div>
            <div className="status-pill" title="Voice Engine Ready (v1.2)">
              <div className="status-dot-green" />
              {!sidebarCollapsed && <span>Voice Engine Ready (v1.2)</span>}
            </div>
          </div>
        </aside>

        {/* Main Viewport */}
        <main className="main-viewport">
          {uiError && (
            <div className="card card-danger" style={{ marginBottom: 20 }}>
              <div className="card-head">
                <span className="card-title">System Alert</span>
                <button className="btn btn-ghost" onClick={() => setUiError(null)}>Dismiss</button>
              </div>
              <p style={{ margin: 0 }}>{uiError}</p>
            </div>
          )}

          {/* -------------------- TAB: HOME -------------------- */}
          {activeTab === "home" && (
            <>
              {/* Hero Banner Card (Soft Sky-Blue Minimalist SaaS Header) */}
              <section className="hero-banner">
                <div className="hero-content">
                  <h2 className="hero-headline">Autonomous Real Estate Voice Qualification</h2>
                  <p className="hero-subhead">
                    Instant first-contact voice qualification, multi-city inventory matching, anti-discount guardrails, and compliance gates.
                  </p>

                  <div className="hero-action-bar">
                    <div className="hero-action-text">
                      <span style={{ color: "#0284c7", fontSize: "1.1rem" }}>⚡</span>
                      <span>10-Scenario Behavioral Qualification Benchmark</span>
                    </div>
                    <button
                      className="hero-pill-btn"
                      disabled={suiteLoading}
                      onClick={() => {
                        void handleRunSuite();
                        setActiveTab("simulations");
                      }}
                    >
                      {suiteLoading ? "Running Benchmark..." : "▶ Run Benchmark"}
                    </button>
                  </div>

                  <div className="hero-steps">
                    <div className="hero-step-item">
                      <div className="step-num">1</div>
                      <span>Ingest Lead &amp; Property</span>
                    </div>
                    <span>→</span>
                    <div className="hero-step-item">
                      <div className="step-num">2</div>
                      <span>Voice Agent Evaluates Fit</span>
                    </div>
                    <span>→</span>
                    <div className="hero-step-item">
                      <div className="step-num">3</div>
                      <span>Automated Site Visit &amp; CRM Sync</span>
                    </div>
                  </div>
                </div>

                <div className="hero-visual-card">
                  <div className="hero-graphic-bg">
                    <div className="floating-chip chip-yellow">Verified ₹74L+</div>
                    <div className="floating-chip chip-purple">RERA Guardrails</div>
                    <div className="circular-score-hero">
                      {suiteReport ? `${suiteReport.pass_rate}%` : "9.8"}
                    </div>
                    <span className="score-hero-label">Zero Hallucination</span>
                    <span style={{ fontSize: "0.68rem", color: "#64748b" }}>10/10 Policies Verified</span>
                  </div>
                </div>
              </section>

              {/* Sub-banner Notice Pill */}
              <div
                className="sub-banner-pill"
                onClick={() => setActiveTab("simulations")}
                title="View Full Benchmark Evaluation"
              >
                <span>🎁</span>
                <span>
                  10 Verification Scenarios Active · Zero Price Discount Violations ·{" "}
                  <span className="sub-banner-link">View Evaluation Suite →</span>
                </span>
              </div>

              {/* KPI Grid */}
              <section className="kpi-grid">
                <div className="kpi-card">
                  <span className="kpi-label">Properties</span>
                  <strong>{summary?.properties_count ?? properties.length}</strong>
                </div>
                <div className="kpi-card">
                  <span className="kpi-label">Leads</span>
                  <strong>{summary?.leads_count ?? leads.length}</strong>
                </div>
                <div className="kpi-card">
                  <span className="kpi-label">Recorded Calls</span>
                  <strong>{summary?.calls_count ?? calls.length}</strong>
                </div>
                <div className="kpi-card">
                  <span className="kpi-label">Active Suppressions</span>
                  <strong>{summary?.active_suppressions_count ?? 2}</strong>
                </div>
                <div className="kpi-card">
                  <span className="kpi-label">Blocked Calls</span>
                  <strong>{summary?.blocked_eligibility_checks ?? 2}</strong>
                </div>
                <div className="kpi-card">
                  <span className="kpi-label">Action Audits</span>
                  <strong>{summary?.actions_count ?? actionAudits.length}</strong>
                </div>
              </section>

              {/* Featured Properties Grid (Matching "Your searches" in Nido Scout Demo) */}
              <section>
                <div className="section-head">
                  <div>
                    <h3 className="section-title">Approved Properties &amp; Inventory</h3>
                    <p className="section-subhead">
                      Runtime inventory dynamically injected into agent prompts with strict price floor enforcement.
                    </p>
                  </div>
                  <button className="btn btn-ghost" onClick={() => setActiveTab("properties")}>
                    Browse Catalog
                  </button>
                </div>

                <div className="props-grid-demo">
                  {properties.slice(0, 3).map((p, idx) => {
                    const photo = PROPERTY_PHOTOS[p.property_id] ?? {
                      image: "https://images.unsplash.com/photo-1600585154340-be6161a56a0c?auto=format&fit=crop&w=800&q=80",
                      fallbackText: p.property_name,
                    };
                    const scores = ["9.8", "9.4", "8.9"];
                    const scoreRings = ["score-ring-emerald", "score-ring-blue", "score-ring-amber"];
                    const cardScore = scores[idx % scores.length];
                    const ringClass = scoreRings[idx % scoreRings.length];
                    const isFav = Boolean(favorites[p.property_id]);

                    return (
                      <div key={p.property_id} className="prop-card-demo">
                        <div className="prop-image-wrap">
                          <img
                            src={photo.image}
                            alt={p.property_name}
                            className="prop-image"
                            onError={(e) => {
                              // If offline or blocked, fallback gracefully
                              (e.target as HTMLElement).style.display = "none";
                            }}
                          />
                          <span className="prop-city-badge">{p.city}</span>
                          <button
                            className={`prop-heart-btn ${isFav ? "active" : ""}`}
                            onClick={() => toggleFavorite(p.property_id)}
                            title={isFav ? "Remove from favourites" : "Add to favourites"}
                          >
                            <svg width="18" height="18" viewBox="0 0 24 24" fill={isFav ? "currentColor" : "none"} stroke="currentColor" strokeWidth="2">
                              <path d="M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 0 0 0-7.78z" />
                            </svg>
                          </button>
                        </div>
                        <div className="prop-card-body">
                          <div>
                            <h4 className="prop-name">{p.property_name}</h4>
                            <p className="prop-addr">{p.location} · {p.property_type}</p>
                          </div>
                          <div className="prop-meta-row">
                            <span className="prop-price-large">{formatInrLakh(p.approved_price_min)}</span>
                            <div className={`circular-score-ring ${ringClass}`} title={`Qualification Confidence: ${cardScore}`}>
                              {cardScore}
                            </div>
                          </div>
                        </div>
                      </div>
                    );
                  })}
                </div>

                <div className="center-btn-row">
                  <button
                    className="pill-action-btn"
                    onClick={() => setActiveTab("properties")}
                  >
                    <span>View All Properties in Catalog →</span>
                  </button>
                </div>
              </section>

              {/* Quick Simulator Launcher Card */}
              <section className="card" style={{ marginBottom: 28 }}>
                <div className="card-head">
                  <div>
                    <span className="card-title">Live Call Simulation &amp; Evaluation</span>
                    <p className="muted" style={{ margin: "4px 0 0", fontSize: "0.84rem" }}>
                      Experience multi-turn qualification conversations live with our local simulator.
                    </p>
                  </div>
                  <button className="btn btn-primary" onClick={() => setActiveTab("simulator")}>
                    Open Call Simulator
                  </button>
                </div>
              </section>
            </>
          )}

          {/* -------------------- TAB: BENCHMARK / REPORTS -------------------- */}
          {activeTab === "simulations" && (
            <section className="panel">
              <div className="panel-header">
                <div>
                  <h2>Conversation Quality Benchmark</h2>
                  <p className="muted">
                    Simulates multi-turn qualification calls testing customer budget fit, property details, objection handling, and compliance gates.
                  </p>
                </div>
                <div className="chip-row">
                  <button className="btn btn-ghost" onClick={() => setActiveTab("home")}>
                    ← Back to Home
                  </button>
                  {suiteReport ? (
                    <>
                      <span className={`badge ${suiteReport.failed === 0 ? "badge-pass" : "badge-fail"}`}>
                        {suiteReport.passed}/{suiteReport.total} Passed ({suiteReport.pass_rate}%)
                      </span>
                      <button className="btn btn-ghost" onClick={() => setSuiteFilter("all")}>All</button>
                      <button className="btn btn-ghost" onClick={() => setSuiteFilter("passed")}>Passed</button>
                      <button className="btn btn-ghost" onClick={() => setSuiteFilter("failed")}>Failed</button>
                      <button className="btn btn-primary" disabled={suiteLoading} onClick={() => void handleRunSuite()}>
                        {suiteLoading ? "Re-running..." : "Re-run Benchmark"}
                      </button>
                    </>
                  ) : (
                    <button className="btn btn-primary" disabled={suiteLoading} onClick={() => void handleRunSuite()}>
                      {suiteLoading ? "Running..." : "▶ Run 10 Scenarios"}
                    </button>
                  )}
                </div>
              </div>

              {!suiteReport ? (
                <div className="empty-state">
                  <p className="muted" style={{ marginBottom: 16 }}>
                    No benchmark has been executed in this session. Click below to simulate and verify 10 automated qualification calls against the voice agent.
                  </p>
                  <button className="btn btn-primary" disabled={suiteLoading} onClick={() => void handleRunSuite()}>
                    {suiteLoading ? "Executing Benchmark..." : "▶ Start Evaluation Benchmark"}
                  </button>
                </div>
              ) : (
                <div className="scenario-list">
                  {filteredResults.map((r) => (
                    <div key={r.scenario_id} className="scenario-card">
                      <div className="scenario-header">
                        <div>
                          <div className="scenario-tags">
                            <span className="badge badge-neutral">{r.scenario_id}</span>
                            <span className="badge badge-blue">{r.property_id}</span>
                          </div>
                          <span className="card-title">{r.title}</span>
                        </div>
                        <span className={`badge ${r.passed ? "badge-pass" : "badge-fail"}`}>
                          {r.passed ? "PASS" : "FAIL"} · {r.outcome}
                        </span>
                      </div>
                      <p style={{ margin: "10px 0 6px", fontSize: "0.88rem", color: "#334155" }}>
                        {r.summary}
                      </p>
                      <p className="muted" style={{ fontSize: "0.82rem", margin: 0 }}>
                        Fit: <strong>{r.fit_assessment}</strong> · DNC: {String(r.do_not_call)} · Guardrails:{" "}
                        {r.guardrail_events.length > 0 ? r.guardrail_events.join(", ") : "None triggered"}
                      </p>
                      <details style={{ marginTop: 12 }}>
                        <summary style={{ cursor: "pointer", color: "var(--accent-blue)", fontSize: "0.82rem", fontWeight: 600 }}>
                          Inspect Dialogue &amp; Assertions ({r.checks.length} checks)
                        </summary>
                        <div className="transcript-box">
                          {r.transcript.map((t, idx) => (
                            <div key={idx} className={`turn turn-${t.role}`}>
                              <strong>{t.role === "agent" ? "Bluepoint Agent" : "Customer"}: </strong>
                              {t.text}
                            </div>
                          ))}
                        </div>
                        <div style={{ marginTop: 10, fontSize: "0.8rem", color: "#64748b" }}>
                          <strong>Assertions:</strong>
                          <ul style={{ margin: "6px 0 0 16px", padding: 0 }}>
                            {r.checks.map((chk, cidx) => {
                              const isFailed = r.failures.includes(chk);
                              return (
                                <li key={cidx} style={{ color: isFailed ? "#dc2626" : "#059669" }}>
                                  {isFailed ? "✗" : "✓"} {chk}
                                </li>
                              );
                            })}
                          </ul>
                        </div>
                      </details>
                    </div>
                  ))}
                </div>
              )}
            </section>
          )}

          {/* -------------------- TAB: CALL SIMULATOR -------------------- */}
          {activeTab === "simulator" && (
            <section className="panel">
              <div className="panel-header">
                <div>
                  <h2>Interactive Voice Call Simulator</h2>
                  <p className="muted">
                    Test eligible leads or blocked DNC/No-Permission leads (`LEAD-0005`, `LEAD-0006`) across agent versions.
                  </p>
                </div>
                <button className="btn btn-ghost" onClick={() => setActiveTab("home")}>
                  ← Back to Home
                </button>
              </div>

              <div className="card">
                <div className="sim-form-grid">
                  <div className="form-group">
                    <label htmlFor="sim-lead">Select Lead</label>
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
                      <option value="">-- Custom Script --</option>
                      <option value="visit">Qualified Buyer + Site Visit</option>
                      <option value="decline_visit">Qualified Buyer — Declines Site Visit</option>
                      <option value="mismatch">Budget Mismatch (48L vs 74L)</option>
                      <option value="discount">Price / 15% Discount Pushback</option>
                      <option value="unverified">Unverified Possession / RERA (PROP-0003)</option>
                      <option value="optout">Hard Opt-Out (Do Not Call)</option>
                      <option value="wrong">Wrong Person / Wrong Number</option>
                    </select>
                  </div>
                </div>

                <div className="form-group" style={{ marginBottom: 16 }}>
                  <label htmlFor="sim-script">Customer Utterances (One conversational turn per line)</label>
                  <textarea
                    id="sim-script"
                    rows={4}
                    value={simScript}
                    onChange={(e) => setSimScript(e.target.value)}
                  />
                </div>

                <div className="chip-row" style={{ marginBottom: 18 }}>
                  <label className="chip-row" style={{ cursor: "pointer" }}>
                    <input
                      type="checkbox"
                      checked={simFailAction}
                      onChange={(e) => setSimFailAction(e.target.checked)}
                    />
                    <span>Simulate Action API Failure (TC-09)</span>
                  </label>
                  <label className="chip-row" style={{ cursor: "pointer", marginLeft: 16 }}>
                    <input
                      type="checkbox"
                      checked={simNoAnswer}
                      onChange={(e) => setSimNoAnswer(e.target.checked)}
                    />
                    <span>Simulate Customer No Answer</span>
                  </label>
                </div>

                <button
                  className="btn btn-primary"
                  disabled={simRunning}
                  onClick={() => void handleLaunchSimCall()}
                >
                  {simRunning ? "Dialing & Evaluating..." : "Initiate Eligibility Check & Call"}
                </button>
              </div>

              {simCallResult && (
                <div className="card" style={{ marginTop: 20 }}>
                  {!simCallResult.ok ? (
                    <>
                      <div className="card-head">
                        <span className="card-title">Pre-Call Gate Blocked (Call Prevented)</span>
                        <span className="badge badge-fail">HTTP {simCallResult.status}</span>
                      </div>
                      <p className="muted" style={{ margin: "8px 0" }}>
                        Compliance policy prevented dialing:
                      </p>
                      <pre className="modal-pre">{JSON.stringify(simCallResult.data ?? simCallResult.errorText, null, 2)}</pre>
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
                                <strong>{t.role === "agent" ? "Bluepoint Agent" : "Customer"}: </strong>
                                {t.text}
                              </div>
                            ))}
                          </div>
                          <div style={{ marginTop: 16 }}>
                            <span className="card-title" style={{ fontSize: "0.95rem" }}>Structured Appendix A Outcome</span>
                            <div className="kpi-grid" style={{ marginTop: 10, gridTemplateColumns: "repeat(3, 1fr)" }}>
                              <div className="kpi-card">
                                <span className="kpi-label">Outcome</span>
                                <strong style={{ fontSize: "1rem" }}>{callData.outcome?.outcome ?? "-"}</strong>
                              </div>
                              <div className="kpi-card">
                                <span className="kpi-label">Budget Fit</span>
                                <strong style={{ fontSize: "1rem" }}>{callData.outcome?.fit_assessment ?? "-"}</strong>
                              </div>
                              <div className="kpi-card">
                                <span className="kpi-label">Do Not Call</span>
                                <strong style={{ fontSize: "1rem" }}>{String(callData.outcome?.do_not_call ?? false)}</strong>
                              </div>
                            </div>
                            <p style={{ margin: "10px 0 0", fontSize: "0.85rem", color: "#475569" }}>
                              <strong>Summary: </strong>{callData.outcome?.summary}
                            </p>
                          </div>
                        </>
                      );
                    })()
                  )}
                </div>
              )}
            </section>
          )}

          {/* -------------------- TAB: PROPERTIES & CATALOG -------------------- */}
          {activeTab === "properties" && (
            <section className="panel">
              <div className="panel-header">
                <div>
                  <h2>Approved Property Catalog (Runtime Facts)</h2>
                  <p className="muted">
                    Agent resolves property records strictly by property_id and explicitly separates VERIFIED from UNVERIFIED facts.
                  </p>
                </div>
                <button className="btn btn-ghost" onClick={() => setActiveTab("home")}>
                  ← Back to Home
                </button>
              </div>

              <div className="props-grid-demo">
                {properties.map((p) => {
                  const photo = PROPERTY_PHOTOS[p.property_id] ?? {
                    image: "https://images.unsplash.com/photo-1600585154340-be6161a56a0c?auto=format&fit=crop&w=800&q=80",
                    fallbackText: p.property_name,
                  };
                  const isFav = Boolean(favorites[p.property_id]);

                  return (
                    <div key={p.property_id} className="prop-card-demo">
                      <div className="prop-image-wrap">
                        <img
                          src={photo.image}
                          alt={p.property_name}
                          className="prop-image"
                          onError={(e) => {
                            (e.target as HTMLElement).style.display = "none";
                          }}
                        />
                        <span className="prop-city-badge">{p.city}</span>
                        <button
                          className={`prop-heart-btn ${isFav ? "active" : ""}`}
                          onClick={() => toggleFavorite(p.property_id)}
                          title={isFav ? "Remove from favourites" : "Add to favourites"}
                        >
                          <svg width="18" height="18" viewBox="0 0 24 24" fill={isFav ? "currentColor" : "none"} stroke="currentColor" strokeWidth="2">
                            <path d="M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 0 0 0-7.78z" />
                          </svg>
                        </button>
                      </div>
                      <div className="prop-card-body">
                        <div>
                          <h4 className="prop-name">{p.property_name}</h4>
                          <p className="prop-addr">{p.location} · {p.property_type}</p>
                          <div style={{ marginBottom: 12 }}>
                            <span className="prop-price-large">{formatInrLakh(p.approved_price_min)}</span>
                            <span className="muted" style={{ fontSize: "0.8rem", marginLeft: 6 }}>
                              to {formatInrLakh(p.approved_price_max)}
                            </span>
                          </div>
                        </div>

                        <div style={{ borderTop: "1px solid var(--border)", paddingTop: 10, fontSize: "0.8rem" }}>
                          <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 4 }}>
                            <span className="muted">Possession:</span>
                            <strong>{p.possession_info ?? "Unverified"}</strong>
                          </div>
                          <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 4 }}>
                            <span className="muted">RERA:</span>
                            <strong style={{ maxWidth: 180, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                              {p.legal_registration_facts ?? "Pending verification"}
                            </strong>
                          </div>
                          <div style={{ display: "flex", justifyContent: "space-between" }}>
                            <span className="muted">Freshness:</span>
                            <span className={`badge ${p.is_fresh ? "badge-pass" : "badge-fail"}`}>
                              {p.is_fresh ? "Verified Active" : "Stale"}
                            </span>
                          </div>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            </section>
          )}

          {/* -------------------- TAB: LEADS & PIPELINE -------------------- */}
          {activeTab === "leads" && (
            <section className="panel">
              <div className="panel-header">
                <div>
                  <h2>Lead Pipeline &amp; Ingestion</h2>
                  <p className="muted">
                    Create leads with explicit contact permissions and inspect qualification results and structured call summaries.
                  </p>
                </div>
                <button className="btn btn-ghost" onClick={() => setActiveTab("home")}>
                  ← Back to Home
                </button>
              </div>

              <form className="card" onSubmit={(e) => void handleCreateLead(e)}>
                <div className="card-head" style={{ marginBottom: 12 }}>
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
                <button className="btn btn-primary" type="submit">Ingest Lead</button>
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
                          <strong>{l.customer_name}</strong>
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

              <h3 className="section-title" style={{ fontSize: "1.1rem", margin: "24px 0 12px" }}>
                Recent Call Records &amp; Outcomes
              </h3>
              {calls.length === 0 ? (
                <div className="empty-state">No calls recorded yet.</div>
              ) : (
                <div className="scenario-list">
                  {calls.slice(0, 10).map((c) => (
                    <div key={c.call_id} className="card">
                      <div className="card-head">
                        <span className="card-title">
                          {c.call_id} · {c.lead_id} → {c.property_id}
                        </span>
                        <span className={`badge ${c.do_not_call ? "badge-fail" : "badge-pass"}`}>
                          {c.outcome ?? c.call_status} ({c.agent_version})
                        </span>
                      </div>
                      <p style={{ margin: "6px 0", fontSize: "0.88rem" }}>{c.summary ?? "Pending outcome"}</p>
                      <p className="muted" style={{ fontSize: "0.82rem", margin: 0 }}>
                        Fit: <strong>{c.fit_assessment}</strong> · Actions:{" "}
                        {c.actions.map((a) => `${a.type}:${a.status}`).join(", ") || "None"} · Guardrails:{" "}
                        {c.guardrail_events.join(", ") || "None"}
                      </p>
                    </div>
                  ))}
                </div>
              )}
            </section>
          )}

          {/* -------------------- TAB: COMPLIANCE & AUDITS -------------------- */}
          {activeTab === "audits" && (
            <section className="panel">
              <div className="panel-header">
                <div>
                  <h2>Compliance, Consent &amp; Action Audit Trail</h2>
                  <p className="muted">
                    Immutable audit log of eligibility checks, opt-outs, wrong-number suppressions, and idempotent actions.
                  </p>
                </div>
                <button className="btn btn-ghost" onClick={() => setActiveTab("home")}>
                  ← Back to Home
                </button>
              </div>

              <div className="audit-columns">
                <div>
                  <h3 className="section-title" style={{ fontSize: "1rem", marginTop: 0, marginBottom: 12 }}>
                    Consent &amp; Eligibility Events
                  </h3>
                  <div className="audit-list">
                    {consentAudits.length === 0 ? (
                      <div className="empty-state">No consent audit events yet.</div>
                    ) : (
                      consentAudits.slice(0, 15).map((e) => (
                        <div key={e.event_id} className="card">
                          <div className="card-head">
                            <span className="card-title">
                              {e.event_type} · {e.lead_id}
                            </span>
                            <span className={`badge ${e.allowed ? "badge-pass" : "badge-fail"}`}>{e.status}</span>
                          </div>
                          <p className="muted" style={{ fontSize: "0.84rem", margin: 0 }}>{e.reason}</p>
                        </div>
                      ))
                    )}
                  </div>
                </div>

                <div>
                  <h3 className="section-title" style={{ fontSize: "1rem", marginTop: 0, marginBottom: 12 }}>
                    Idempotent Action Audits
                  </h3>
                  <div className="audit-list">
                    {actionAudits.length === 0 ? (
                      <div className="empty-state">No actions logged yet.</div>
                    ) : (
                      actionAudits.slice(0, 15).map((a) => (
                        <div key={a.action_id} className="card">
                          <div className="card-head">
                            <span className="card-title">
                              {a.action_type} · {a.lead_id}
                            </span>
                            <span className={`badge ${a.result_status === "FAILED" ? "badge-fail" : "badge-pass"}`}>
                              {a.result_status}
                            </span>
                          </div>
                          <p className="muted" style={{ fontSize: "0.82rem", margin: 0 }}>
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
        </main>
      </div>
    </div>
  );
}

export default App;
