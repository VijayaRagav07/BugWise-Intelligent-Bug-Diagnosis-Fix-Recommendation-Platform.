import { useState, useEffect, useCallback } from "react";
import "./App.css";

const API_BASE =
  import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000/api/bugs";

const EMPTY_FILTERS = {
  component: "",
  severity: "",
  priority: "",
  exception_type: "",
  date_from: "",
  date_to: "",
};

const NAV_ITEMS = [
  { id: "submit", label: "New Defect", section: "Intake" },
  { id: "queue", label: "Defect Queue", section: "Intake" },
  { id: "search", label: "Similar Issues", section: "Knowledge Base" },
  { id: "analytics", label: "Pattern Analytics", section: "Insights" },
];

export default function App() {
  const [activeTab, setActiveTab] = useState("queue");
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [bugs, setBugs] = useState([]);
  const [selectedBugId, setSelectedBugId] = useState(null);
  const [loading, setLoading] = useState(false);
  const [banner, setBanner] = useState(null);
  const [latestBugContext, setLatestBugContext] = useState(null);
  const [diagnosingId, setDiagnosingId] = useState(null);
  const [resolvingId, setResolvingId] = useState(null);

  const [title, setTitle] = useState("");
  const [component, setComponent] = useState("JDT / Core");
  const [environment, setEnvironment] = useState("Windows 11 | JDK 21");
  const [description, setDescription] = useState("");
  const [stackTrace, setStackTrace] = useState("");
  const [files, setFiles] = useState([]);

  const [searchQuery, setSearchQuery] = useState("");
  const [similarHits, setSimilarHits] = useState([]);
  const [similarUnavailable, setSimilarUnavailable] = useState(false);
  const [searching, setSearching] = useState(false);

  const [analytics, setAnalytics] = useState(null);
  const [analyticsLoading, setAnalyticsLoading] = useState(false);
  const [filters, setFilters] = useState(EMPTY_FILTERS);
  const [resolveDrafts, setResolveDrafts] = useState({});

  const loadSubmittedBugs = useCallback(async () => {
    try {
      const res = await fetch(`${API_BASE}/`);
      if (res.ok) {
        const list = await res.json();
        setBugs(list);
        setSelectedBugId((prev) => prev || list[0]?.bug_id || null);
        return list;
      }
    } catch (err) {
      console.error("Backend unreachable:", err);
    }
    return [];
  }, []);

  const loadAnalytics = useCallback(
    async (overrideFilters) => {
      const active = overrideFilters ?? filters;
      setAnalyticsLoading(true);
      try {
        const params = new URLSearchParams();
        Object.entries(active).forEach(([k, v]) => {
          if (v && v.trim()) params.set(k, v.trim());
        });
        const qs = params.toString();
        const res = await fetch(`${API_BASE}/analytics${qs ? `?${qs}` : ""}`);
        if (res.ok) {
          setAnalytics(await res.json());
        }
      } catch (err) {
        console.error("Analytics fetch failed:", err);
      } finally {
        setAnalyticsLoading(false);
      }
    },
    [filters]
  );

  useEffect(() => {
    loadSubmittedBugs();
    loadAnalytics(EMPTY_FILTERS);
  }, [loadSubmittedBugs, loadAnalytics]);

  const runRagSearch = async (overrideQuery) => {
    const queryToRun = (overrideQuery ?? searchQuery).trim();
    if (queryToRun.length < 5) return;

    setSearching(true);
    setSimilarUnavailable(false);
    try {
      const res = await fetch(
        `${API_BASE}/similar?q=${encodeURIComponent(queryToRun)}&top_k=5`
      );
      if (res.status === 503) {
        setSimilarHits([]);
        setSimilarUnavailable(true);
        return;
      }
      if (res.ok) setSimilarHits(await res.json());
    } catch (err) {
      console.error("Search failed:", err);
    } finally {
      setSearching(false);
    }
  };

  const handleBugSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setBanner(null);

    try {
      const formData = new FormData();
      formData.append("title", title);
      formData.append("description", description);
      formData.append("stack_trace", stackTrace);
      formData.append("environment", environment);
      formData.append("component", component);
      files.forEach((file) => {
        if (file && file.name) formData.append("files", file);
      });

      const res = await fetch(`${API_BASE}/submit`, {
        method: "POST",
        body: formData,
      });

      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Failed to submit defect report.");

      const ctx = data.bug_context || null;
      setLatestBugContext(ctx);
      setSelectedBugId(data.bug_id);

      const orchStatus = ctx?.orchestration_status || data.status;
      setBanner({
        type: "success",
        text: `Recorded ${data.bug_id} (${data.status} · ${orchStatus}) with ${data.detected_exceptions.length} exception signature(s).`,
      });

      setTitle("");
      setDescription("");
      setStackTrace("");
      setFiles([]);
      await loadSubmittedBugs();
      await loadAnalytics(filters);

      const combinedQuery = `${data.title} ${data.description}`.slice(0, 300);
      setSearchQuery(combinedQuery);
      await runRagSearch(combinedQuery);
      setActiveTab("queue");
    } catch (err) {
      setBanner({ type: "error", text: err.message });
    } finally {
      setLoading(false);
    }
  };

  const handleRunDiagnosis = async (bugId) => {
    setDiagnosingId(bugId);
    setBanner(null);
    try {
      const res = await fetch(
        `${API_BASE}/${encodeURIComponent(bugId)}/diagnose`,
        { method: "POST" }
      );
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data.detail || `Diagnosis failed (${res.status})`);
      }

      const updatedList = await loadSubmittedBugs();
      await loadAnalytics(filters);
      const matched = updatedList.find((b) => b.bug_id === bugId);
      if (matched?.bug_context) {
        setLatestBugContext(matched.bug_context);
      }

      setBanner({
        type: data.m3_status === "FAILED" ? "error" : "success",
        text: `Diagnostics completed for ${bugId} (${data.m3_status}).`,
      });
    } catch (err) {
      setBanner({ type: "error", text: err.message });
    } finally {
      setDiagnosingId(null);
    }
  };

  const handleResolveAndIndex = async (bug) => {
    const draft = resolveDrafts[bug.bug_id] || {};
    const defaultFix =
      bug.confirmed_fix ||
      bug.bug_context?.fix_recommendation?.summary ||
      "";
    const confirmedFix = (draft.confirmed_fix ?? defaultFix).trim();
    const resolutionNotes = (
      draft.resolution_notes ?? (bug.resolution_notes || "Verified in QA")
    ).trim();

    if (confirmedFix.length < 5) {
      setBanner({
        type: "error",
        text: `Provide a confirmed fix (at least 5 characters) for ${bug.bug_id}.`,
      });
      return;
    }

    setResolvingId(bug.bug_id);
    setBanner(null);
    try {
      const res = await fetch(
        `${API_BASE}/${encodeURIComponent(bug.bug_id)}/resolve-and-index`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            confirmed_fix: confirmedFix,
            resolution_notes: resolutionNotes,
          }),
        }
      );
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data.detail || `KB indexing failed (${res.status})`);
      }

      await loadSubmittedBugs();
      await loadAnalytics(filters);
      setBanner({
        type: "success",
        text: `${bug.bug_id} resolved (${
          data.deduplicated ? "deduplicated in KB" : "indexed into KB"
        } · ${data.content_hash}).`,
      });
    } catch (err) {
      setBanner({ type: "error", text: err.message });
    } finally {
      setResolvingId(null);
    }
  };

  const updateFilter = (key, value) => {
    setFilters((prev) => ({ ...prev, [key]: value }));
  };

  const activeBug =
    bugs.find((b) => b.bug_id === selectedBugId) || bugs[0] || null;

  const renderTriageAndLogSection = (ctx) => {
    const triage = ctx?.triage;
    const logAnalysis = ctx?.log_analysis;
    const fp = logAnalysis?.failure_point;
    if (!triage && !logAnalysis) return null;

    return (
      <div className="two-col-grid">
        <div className="surface-block">
          <div className="block-title">Triage Assessment</div>
          {triage ? (
            <>
              <div className="chip-row">
                <span className="pill pill-accent">{triage.severity}</span>
                <span className="pill">{triage.priority}</span>
                <span className="pill">{triage.affected_component}</span>
                <span className="pill">
                  {Math.round((triage.confidence || 0) * 100)}% conf.
                </span>
              </div>
              <p className="body-copy">{triage.reasoning}</p>
            </>
          ) : (
            <p className="muted-copy">No triage output recorded.</p>
          )}
        </div>

        <div className="surface-block">
          <div className="block-title">Log Analysis</div>
          {logAnalysis ? (
            <>
              <div className="chip-row">
                <span className="pill">
                  {logAnalysis.has_stack_trace ? "Trace detected" : "No trace"}
                </span>
                {logAnalysis.exception_type && (
                  <code className="code-chip">{logAnalysis.exception_type}</code>
                )}
              </div>
              <p className="body-copy">
                {fp
                  ? `${fp.class_name || ""} · ${fp.method_name || ""} (${fp.file_name || "?"}:${fp.line_number ?? "?"})`
                  : "No failure frame extracted."}
              </p>
              {logAnalysis.runtime_clues?.length > 0 && (
                <p className="muted-copy">
                  Clues: {logAnalysis.runtime_clues.join(", ")}
                </p>
              )}
            </>
          ) : (
            <p className="muted-copy">No log analysis recorded.</p>
          )}
        </div>
      </div>
    );
  };

  const renderDiagnosisSection = (ctx, bugId) => {
    const rootCause = ctx?.root_cause;
    const fixRec = ctx?.fix_recommendation;
    const diagStatus = ctx?.m3_status;

    return (
      <>
        <div className="toolbar-inline">
          <button
            type="button"
            className="btn-primary"
            onClick={() => handleRunDiagnosis(bugId)}
            disabled={diagnosingId === bugId}
          >
            {diagnosingId === bugId
              ? "Running diagnostics..."
              : diagStatus
                ? "Re-run diagnostics"
                : "Run diagnostics"}
          </button>
          {diagStatus && <span className="pill pill-accent">{diagStatus}</span>}
        </div>

        {(rootCause || fixRec) && (
          <div className="two-col-grid">
            {rootCause && (
              <div className="surface-block">
                <div className="block-title">Root Cause</div>
                <div className="chip-row">
                  <span className="pill pill-accent">
                    {rootCause.fault_category || "Unclassified"}
                  </span>
                  <span className="pill">
                    {Math.round((rootCause.confidence || 0) * 100)}% conf.
                  </span>
                </div>
                <p className="body-copy">{rootCause.probable_root_cause}</p>
                {rootCause.primary_location && (
                  <code className="location-code">{rootCause.primary_location}</code>
                )}
              </div>
            )}

            {fixRec && (
              <div className="surface-block">
                <div className="block-title">Recommended Fix</div>
                <div className="chip-row">
                  <span className="pill">
                    {Math.round((fixRec.confidence || 0) * 100)}% conf.
                  </span>
                </div>
                <p className="body-copy">{fixRec.summary}</p>
                {fixRec.recommended_steps?.length > 0 && (
                  <ol className="step-list">
                    {fixRec.recommended_steps.map((step, idx) => (
                      <li key={idx}>{step}</li>
                    ))}
                  </ol>
                )}
              </div>
            )}
          </div>
        )}
      </>
    );
  };

  const renderMetricBars = (items, emptyLabel) => {
    if (!items || items.length === 0) {
      return <p className="muted-copy">{emptyLabel}</p>;
    }
    const max = Math.max(...items.map((i) => i.count), 1);
    return (
      <div className="bar-stack">
        {items.map((item) => (
          <div key={item.label} className="bar-item">
            <div className="bar-meta">
              <span>{item.label}</span>
              <strong>{item.count}</strong>
            </div>
            <div className="bar-track">
              <div
                className="bar-fill"
                style={{ width: `${Math.round((item.count / max) * 100)}%` }}
              />
            </div>
          </div>
        ))}
      </div>
    );
  };

  const currentTabLabel =
    NAV_ITEMS.find((n) => n.id === activeTab)?.label || "Workspace";

  return (
    <div className="shell">
      <header className="topbar">
        <div className="topbar-left">
          <button
            type="button"
            className="icon-btn"
            aria-label="Toggle navigation"
            onClick={() => setSidebarOpen((o) => !o)}
          >
            ☰
          </button>
          <div className="brand">
            <span className="brand-dot" />
            <span>BugWise</span>
          </div>
        </div>
        <div className="topbar-right">
          <span className="workspace-badge">Production Workspace</span>
          <span className="meta-pill">{bugs.length} records</span>
        </div>
      </header>

      <div className="workspace">
        {sidebarOpen && (
          <aside className="sidebar">
            {["Intake", "Knowledge Base", "Insights"].map((section) => (
              <div key={section} className="nav-group">
                <div className="nav-group-label">{section}</div>
                {NAV_ITEMS.filter((item) => item.section === section).map(
                  (item) => (
                    <button
                      key={item.id}
                      type="button"
                      className={`nav-item ${activeTab === item.id ? "active" : ""}`}
                      onClick={() => {
                        setActiveTab(item.id);
                        if (item.id === "analytics") loadAnalytics(filters);
                      }}
                    >
                      <span>{item.label}</span>
                      {item.id === "queue" && (
                        <span className="nav-count">{bugs.length}</span>
                      )}
                    </button>
                  )
                )}
              </div>
            ))}
          </aside>
        )}

        <main className="content">
          <div className="breadcrumb-row">
            <span className="breadcrumb-muted">Workspace</span>
            <span className="breadcrumb-sep">/</span>
            <span className="breadcrumb-current">{currentTabLabel}</span>
          </div>

          {analytics && (
            <section className="kpi-strip" aria-label="Workspace metrics">
              <div className="kpi-cell">
                <span>Total defects</span>
                <strong>{analytics.total_bugs}</strong>
              </div>
              <div className="kpi-cell">
                <span>Diagnosed</span>
                <strong>{analytics.diagnosed_bugs}</strong>
              </div>
              <div className="kpi-cell">
                <span>Resolved</span>
                <strong>{analytics.resolved_bugs}</strong>
              </div>
              <div className="kpi-cell">
                <span>KB indexed</span>
                <strong>{analytics.kb_approved_bugs}</strong>
              </div>
            </section>
          )}

          {banner && (
            <div className={`toast ${banner.type}`} role="status">
              {banner.text}
            </div>
          )}

          {activeTab === "submit" && (
            <>
              <section className="callout-banner">
                <div>
                  <strong>Structured Defect Intake</strong>
                  <p>
                    IPs, tokens, and ANSI escapes are redacted before persistence.
                    Uploaded logs feed triage and stack-frame extraction automatically.
                  </p>
                </div>
              </section>

              <form className="card" onSubmit={handleBugSubmit}>
                <div className="card-head">
                  <h2>Submit defect report</h2>
                  <p>Provide symptom summary, environment metadata, and optional trace logs.</p>
                </div>

                <div className="two-col-grid">
                  <label className="field">
                    <span>Summary *</span>
                    <input
                      type="text"
                      required
                      minLength={5}
                      placeholder="NullPointerException in ASTParser during build"
                      value={title}
                      onChange={(e) => setTitle(e.target.value)}
                    />
                  </label>
                  <label className="field">
                    <span>Component</span>
                    <input
                      type="text"
                      value={component}
                      onChange={(e) => setComponent(e.target.value)}
                    />
                  </label>
                </div>

                <label className="field">
                  <span>Environment</span>
                  <input
                    type="text"
                    value={environment}
                    onChange={(e) => setEnvironment(e.target.value)}
                  />
                </label>

                <label className="field">
                  <span>Description &amp; reproduction steps *</span>
                  <textarea
                    rows={4}
                    required
                    minLength={10}
                    placeholder="Expected vs. actual behavior..."
                    value={description}
                    onChange={(e) => setDescription(e.target.value)}
                  />
                </label>

                <label className="field">
                  <span>Stack trace</span>
                  <textarea
                    rows={5}
                    className="mono-input"
                    placeholder="Paste stack trace frames..."
                    value={stackTrace}
                    onChange={(e) => setStackTrace(e.target.value)}
                  />
                </label>

                <label className="field">
                  <span>Diagnostic attachments (.log, .txt, .json, .stacktrace)</span>
                  <input
                    type="file"
                    multiple
                    accept=".log,.txt,.json,.stacktrace"
                    onChange={(e) => setFiles(Array.from(e.target.files || []))}
                  />
                </label>

                <button type="submit" className="btn-primary" disabled={loading}>
                  {loading ? "Submitting..." : "Submit & triage"}
                </button>
              </form>

              {latestBugContext && (
                <section className="card">
                  <div className="card-head">
                    <h2>Latest run · {latestBugContext.bug_id}</h2>
                  </div>
                  {renderTriageAndLogSection(latestBugContext)}
                  {renderDiagnosisSection(latestBugContext, latestBugContext.bug_id)}
                </section>
              )}
            </>
          )}

          {activeTab === "queue" && (
            <div className="split-queue">
              <section className="queue-list card">
                <div className="card-head">
                  <h2>Defect queue</h2>
                  <p>Select a record to inspect diagnostics or confirm a fix.</p>
                </div>

                {bugs.length === 0 ? (
                  <p className="muted-copy">No defects submitted yet.</p>
                ) : (
                  <div className="queue-items">
                    {bugs.map((bug) => (
                      <button
                        key={bug.bug_id}
                        type="button"
                        className={`queue-row ${
                          activeBug?.bug_id === bug.bug_id ? "selected" : ""
                        }`}
                        onClick={() => setSelectedBugId(bug.bug_id)}
                      >
                        <div className="queue-row-top">
                          <span className="bug-id">{bug.bug_id}</span>
                          <span
                            className={`status-dot ${
                              bug.kb_approved ? "ok" : ""
                            }`}
                          >
                            {bug.status}
                          </span>
                        </div>
                        <div className="queue-row-title">{bug.title}</div>
                        <div className="queue-row-sub">
                          {bug.component}
                          {bug.kb_approved ? " · KB indexed" : ""}
                        </div>
                      </button>
                    ))}
                  </div>
                )}
              </section>

              <section className="queue-detail card">
                {!activeBug ? (
                  <p className="muted-copy">Select a defect from the queue.</p>
                ) : (
                  <>
                    <div className="detail-head">
                      <div>
                        <div className="chip-row">
                          <span className="bug-id">{activeBug.bug_id}</span>
                          <span className="pill">{activeBug.component}</span>
                          <span className="pill pill-accent">{activeBug.status}</span>
                          {activeBug.kb_approved && (
                            <span className="pill pill-ok">KB indexed</span>
                          )}
                        </div>
                        <h2>{activeBug.title}</h2>
                      </div>
                    </div>

                    <p className="body-copy">{activeBug.description}</p>

                    {activeBug.detected_exceptions?.length > 0 && (
                      <div className="chip-row">
                        {activeBug.detected_exceptions.map((ex) => (
                          <code key={ex} className="code-chip">
                            {ex}
                          </code>
                        ))}
                      </div>
                    )}

                    {renderTriageAndLogSection(activeBug.bug_context)}
                    {renderDiagnosisSection(activeBug.bug_context, activeBug.bug_id)}

                    <div className="resolve-panel">
                      <div className="resolve-top">
                        <h3>Confirm resolution &amp; grow KB</h3>
                        {activeBug.kb_indexed_at && (
                          <span className="mono-muted">
                            {activeBug.kb_indexed_at}
                          </span>
                        )}
                      </div>

                      <div className="two-col-grid">
                        <label className="field">
                          <span>Confirmed fix *</span>
                          <input
                            type="text"
                            placeholder="Verified patch or guard..."
                            value={
                              (resolveDrafts[activeBug.bug_id] || {})
                                .confirmed_fix ??
                              activeBug.confirmed_fix ??
                              activeBug.bug_context?.fix_recommendation
                                ?.summary ??
                              ""
                            }
                            onChange={(e) =>
                              setResolveDrafts((prev) => ({
                                ...prev,
                                [activeBug.bug_id]: {
                                  ...prev[activeBug.bug_id],
                                  confirmed_fix: e.target.value,
                                },
                              }))
                            }
                          />
                        </label>
                        <label className="field">
                          <span>Verification notes</span>
                          <input
                            type="text"
                            placeholder="Build / JDK / test notes"
                            value={
                              (resolveDrafts[activeBug.bug_id] || {})
                                .resolution_notes ??
                              (activeBug.resolution_notes || "")
                            }
                            onChange={(e) =>
                              setResolveDrafts((prev) => ({
                                ...prev,
                                [activeBug.bug_id]: {
                                  ...prev[activeBug.bug_id],
                                  resolution_notes: e.target.value,
                                },
                              }))
                            }
                          />
                        </label>
                      </div>

                      <button
                        type="button"
                        className="btn-primary toolbar-inline"
                        disabled={resolvingId === activeBug.bug_id}
                        onClick={() => handleResolveAndIndex(activeBug)}
                      >
                        {resolvingId === activeBug.bug_id
                          ? "Indexing..."
                          : activeBug.kb_approved
                            ? "Re-verify & deduplicate"
                            : "Resolve & index to KB"}
                      </button>
                    </div>
                  </>
                )}
              </section>
            </div>
          )}

          {activeTab === "search" && (
            <section className="card">
              <div className="card-head">
                <h2>Historical &amp; KB similarity search</h2>
                <p>Matches against indexed records and approved resolutions.</p>
              </div>

              <div className="search-bar">
                <input
                  type="text"
                  placeholder="Search stack frames, exceptions, or symptoms..."
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && runRagSearch()}
                />
                <button
                  type="button"
                  className="btn-primary"
                  onClick={() => runRagSearch()}
                  disabled={searching}
                >
                  {searching ? "Searching..." : "Search"}
                </button>
              </div>

              {similarUnavailable ? (
                <div className="toast error">
                  Vector index unavailable (HTTP 503).
                </div>
              ) : similarHits.length === 0 ? (
                <p className="muted-copy">Run a query to inspect matching defects.</p>
              ) : (
                <div className="table-wrap">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th>ID</th>
                        <th>Component</th>
                        <th>Status</th>
                        <th>Match</th>
                        <th>Excerpt</th>
                      </tr>
                    </thead>
                    <tbody>
                      {similarHits.map((hit) => (
                        <tr key={hit.chunk_id}>
                          <td className="mono-cell">{hit.original_bug_id}</td>
                          <td>{hit.component}</td>
                          <td>{hit.resolution}</td>
                          <td>{(hit.similarity_score * 100).toFixed(1)}%</td>
                          <td className="excerpt-cell">{hit.content}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </section>
          )}

          {activeTab === "analytics" && (
            <section className="card">
              <div className="card-head">
                <h2>Defect pattern analytics</h2>
                <p>Filter distributions, root-cause categories, and clusters.</p>
              </div>

              <div className="filter-row">
                <input
                  type="text"
                  placeholder="Component"
                  value={filters.component}
                  onChange={(e) => updateFilter("component", e.target.value)}
                />
                <input
                  type="text"
                  placeholder="Severity"
                  value={filters.severity}
                  onChange={(e) => updateFilter("severity", e.target.value)}
                />
                <input
                  type="text"
                  placeholder="Priority"
                  value={filters.priority}
                  onChange={(e) => updateFilter("priority", e.target.value)}
                />
                <input
                  type="text"
                  placeholder="Exception"
                  value={filters.exception_type}
                  onChange={(e) => updateFilter("exception_type", e.target.value)}
                />
                <input
                  type="date"
                  value={filters.date_from}
                  onChange={(e) => updateFilter("date_from", e.target.value)}
                />
                <input
                  type="date"
                  value={filters.date_to}
                  onChange={(e) => updateFilter("date_to", e.target.value)}
                />
              </div>

              <div className="toolbar-inline">
                <button
                  type="button"
                  className="btn-primary"
                  onClick={() => loadAnalytics(filters)}
                  disabled={analyticsLoading}
                >
                  {analyticsLoading ? "Updating..." : "Apply filters"}
                </button>
                <button
                  type="button"
                  className="btn-ghost"
                  onClick={() => {
                    setFilters(EMPTY_FILTERS);
                    loadAnalytics(EMPTY_FILTERS);
                  }}
                >
                  Reset
                </button>
              </div>

              {analytics && (
                <>
                  <div className="two-col-grid">
                    <div className="surface-block">
                      <div className="block-title">Components</div>
                      {renderMetricBars(analytics.by_component, "No data.")}
                    </div>
                    <div className="surface-block">
                      <div className="block-title">Severity</div>
                      {renderMetricBars(analytics.by_severity, "No data.")}
                    </div>
                    <div className="surface-block">
                      <div className="block-title">Exceptions</div>
                      {renderMetricBars(analytics.by_exception, "No data.")}
                    </div>
                    <div className="surface-block">
                      <div className="block-title">Root-cause categories</div>
                      {renderMetricBars(
                        analytics.by_fault_category,
                        "No data."
                      )}
                    </div>
                  </div>

                  <div className="surface-block">
                    <div className="block-title">Clusters</div>
                    {analytics.clusters?.length ? (
                      <div className="cluster-list">
                        {analytics.clusters.map((c) => (
                          <div key={c.cluster_key} className="cluster-row">
                            <div>
                              <strong>{c.cluster_key}</strong>
                              <div className="muted-copy">
                                {c.bug_ids.join(", ")}
                              </div>
                            </div>
                            <span className="pill pill-accent">{c.count}</span>
                          </div>
                        ))}
                      </div>
                    ) : (
                      <p className="muted-copy">No clusters available.</p>
                    )}
                  </div>
                </>
              )}
            </section>
          )}
        </main>
      </div>
    </div>
  );
}