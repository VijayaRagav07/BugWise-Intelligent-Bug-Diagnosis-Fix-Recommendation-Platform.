import { useState, useEffect } from "react";
import "./App.css";

const API_BASE = "http://127.0.0.1:8000/api/bugs";

export default function App() {
  const [activeTab, setActiveTab] = useState("submit");
  const [bugs, setBugs] = useState([]);
  const [loading, setLoading] = useState(false);
  const [banner, setBanner] = useState(null);
  const [latestBugContext, setLatestBugContext] = useState(null);
  const [diagnosingId, setDiagnosingId] = useState(null);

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

  const loadSubmittedBugs = async () => {
    try {
      const res = await fetch(`${API_BASE}/`);
      if (res.ok) {
        const list = await res.json();
        setBugs(list);
        return list;
      }
    } catch (err) {
      console.error("Backend unreachable:", err);
    }
    return [];
  };

  useEffect(() => {
    loadSubmittedBugs();
  }, []);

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

      const orchStatus = ctx?.orchestration_status || data.status;
      setBanner({
        type: "success",
        text: `Defect ${data.bug_id} persisted (${data.status} / ${orchStatus})! Auto-detected ${data.detected_exceptions.length} exception signature(s).`,
      });

      setTitle("");
      setDescription("");
      setStackTrace("");
      setFiles([]);
      await loadSubmittedBugs();

      const combinedQuery = `${data.title} ${data.description}`.slice(0, 300);
      setSearchQuery(combinedQuery);
      await runRagSearch(combinedQuery);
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
      const res = await fetch(`${API_BASE}/${encodeURIComponent(bugId)}/diagnose`, {
        method: "POST",
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data.detail || `Diagnosis failed (${res.status})`);
      }

      const updatedList = await loadSubmittedBugs();
      const matched = updatedList.find((b) => b.bug_id === bugId);
      if (matched?.bug_context) {
        setLatestBugContext(matched.bug_context);
      } else {
        setLatestBugContext((prev) => ({
          ...(prev || { bug_id: bugId }),
          bug_id: bugId,
          m3_status: data.m3_status,
          root_cause: data.root_cause,
          fix_recommendation: data.fix_recommendation,
          errors: data.errors || [],
        }));
      }

      setBanner({
        type: data.m3_status === "FAILED" ? "error" : "success",
        text: `Milestone 3 diagnosis for ${bugId}: ${data.m3_status}${
          data.errors?.length ? ` (${data.errors.join(" | ")})` : ""
        }`,
      });
    } catch (err) {
      setBanner({ type: "error", text: err.message });
    } finally {
      setDiagnosingId(null);
    }
  };

  const renderM3Cards = (ctx, bugId) => {
    const rootCause = ctx?.root_cause;
    const fixRec = ctx?.fix_recommendation;
    const m3Status = ctx?.m3_status;

    return (
      <>
        <div className="record-meta" style={{ marginTop: "0.75rem" }}>
          <button
            type="button"
            className="primary-btn"
            onClick={() => handleRunDiagnosis(bugId)}
            disabled={diagnosingId === bugId}
          >
            {diagnosingId === bugId
              ? "Running M3 Diagnosis..."
              : m3Status
                ? "Re-run M3 Diagnosis"
                : "Run M3 Diagnosis"}
          </button>
          {m3Status && <span className="gold-pill">M3: {m3Status}</span>}
        </div>

        {(rootCause || fixRec) && (
          <div className="form-grid" style={{ marginTop: "0.75rem" }}>
            {rootCause && (
              <article className="record-card">
                <h4>Root Cause Analysis (M3.1)</h4>
                <div className="record-meta">
                  <span className="gold-pill">{rootCause.fault_category || "Unknown"}</span>
                  <span className="neutral-pill">
                    Confidence: {Math.round((rootCause.confidence || 0) * 100)}%
                  </span>
                </div>
                <p className="record-desc">{rootCause.probable_root_cause}</p>
                {rootCause.primary_location && (
                  <p className="record-desc">
                    Location: <code>{rootCause.primary_location}</code>
                  </p>
                )}
                {rootCause.supporting_evidence?.length > 0 && (
                  <ul className="record-desc">
                    {rootCause.supporting_evidence.map((item, idx) => (
                      <li key={idx}>{item}</li>
                    ))}
                  </ul>
                )}
              </article>
            )}

            {fixRec && (
              <article className="record-card">
                <h4>Fix Recommendation (M3.2)</h4>
                <div className="record-meta">
                  <span className="neutral-pill">
                    Confidence: {Math.round((fixRec.confidence || 0) * 100)}%
                  </span>
                  {fixRec.grounded_in_bug_ids?.length > 0 && (
                    <span className="neutral-pill">
                      Refs: {fixRec.grounded_in_bug_ids.join(", ")}
                    </span>
                  )}
                </div>
                <p className="record-desc">{fixRec.summary}</p>
                {fixRec.recommended_steps?.length > 0 && (
                  <ol className="record-desc">
                    {fixRec.recommended_steps.map((step, idx) => (
                      <li key={idx}>{step}</li>
                    ))}
                  </ol>
                )}
                {fixRec.code_suggestion && (
                  <pre className="record-body">
                    <code>{fixRec.code_suggestion}</code>
                  </pre>
                )}
                {fixRec.verification_steps?.length > 0 && (
                  <p className="record-desc">
                    Verify: {fixRec.verification_steps.join(" • ")}
                  </p>
                )}
              </article>
            )}
          </div>
        )}
      </>
    );
  };

  const triage = latestBugContext?.triage;
  const logAnalysis = latestBugContext?.log_analysis;
  const fp = logAnalysis?.failure_point;

  return (
    <div className="app-shell">
      <header className="top-header">
        <div className="header-inner">
          <h1>Autonomous Defect Intelligence System</h1>
          <p className="subtitle">
            Defect Ingestion Portal (M1.3), Multi-Agent Triage &amp; Log Analysis (M2), Root Cause &amp; Fix (M3), &amp; FAISS KB
          </p>
        </div>
      </header>

      <main className="main-content">
        <nav className="tab-bar">
          <button
            className={activeTab === "submit" ? "tab-btn active" : "tab-btn"}
            onClick={() => setActiveTab("submit")}
          >
            Submit Defect Report
          </button>
          <button
            className={activeTab === "search" ? "tab-btn active" : "tab-btn"}
            onClick={() => setActiveTab("search")}
          >
            Historical RAG Search
          </button>
          <button
            className={activeTab === "queue" ? "tab-btn active" : "tab-btn"}
            onClick={() => setActiveTab("queue")}
          >
            Submitted Queue ({bugs.length})
          </button>
        </nav>

        {banner && <div className={`banner ${banner.type}`}>{banner.text}</div>}

        {activeTab === "submit" && (
          <>
            <form className="panel" onSubmit={handleBugSubmit}>
              <div className="panel-header">
                <h2>Ingest New Defect Report</h2>
                <p>IP addresses, tokens, and ANSI codes are automatically scrubbed prior to persistence.</p>
              </div>

              <div className="form-grid">
                <label className="field">
                  <span>Defect Summary / Title *</span>
                  <input
                    type="text"
                    required
                    minLength={5}
                    placeholder="e.g., NullPointerException in org.eclipse.jdt when opening editor"
                    value={title}
                    onChange={(e) => setTitle(e.target.value)}
                  />
                </label>

                <label className="field">
                  <span>Target Component</span>
                  <input
                    type="text"
                    value={component}
                    onChange={(e) => setComponent(e.target.value)}
                  />
                </label>
              </div>

              <label className="field">
                <span>Runtime Environment (OS / JDK / Build)</span>
                <input
                  type="text"
                  value={environment}
                  onChange={(e) => setEnvironment(e.target.value)}
                />
              </label>

              <label className="field">
                <span>Observed Behavior &amp; Reproduction Steps *</span>
                <textarea
                  rows={4}
                  required
                  minLength={10}
                  placeholder="Describe expected vs. actual behavior..."
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                />
              </label>

              <label className="field">
                <span>Raw Stack Trace (Optional)</span>
                <textarea
                  rows={5}
                  className="code-input"
                  placeholder="Paste stack trace frames here..."
                  value={stackTrace}
                  onChange={(e) => setStackTrace(e.target.value)}
                />
              </label>

              <label className="field">
                <span>Attach Diagnostic Logs (.log, .txt, .json, .stacktrace)</span>
                <input
                  type="file"
                  multiple
                  accept=".log,.txt,.json,.stacktrace"
                  onChange={(e) => setFiles(Array.from(e.target.files || []))}
                />
              </label>

              <button type="submit" className="primary-btn" disabled={loading}>
                {loading ? "Validating, Triaging & Indexing..." : "Submit Report & Run M2 Agents"}
              </button>
            </form>

            {latestBugContext && (
              <section className="panel" style={{ marginTop: "1.25rem" }}>
                <div className="panel-header">
                  <h2>Milestone 2 &amp; 3 Output — {latestBugContext.bug_id}</h2>
                  <p>
                    Orchestration: <strong>{latestBugContext.orchestration_status || "COMPLETE"}</strong> | Logs:{" "}
                    {latestBugContext.has_logs ? "Yes" : "No"}
                  </p>
                </div>

                {latestBugContext.errors?.length > 0 && (
                  <div className="banner error">
                    {latestBugContext.errors.join(" | ")}
                  </div>
                )}

                <div className="form-grid">
                  <article className="record-card">
                    <h3>Triage Agent (M2.1)</h3>
                    {triage ? (
                      <>
                        <div className="record-meta">
                          <span className="gold-pill">{triage.severity}</span>
                          <span className="neutral-pill">{triage.priority}</span>
                          <span className="neutral-pill">{triage.affected_component}</span>
                          <span className="neutral-pill">
                            Confidence: {Math.round((triage.confidence || 0) * 100)}%
                          </span>
                        </div>
                        <p className="record-desc">{triage.reasoning}</p>
                      </>
                    ) : (
                      <p className="empty-state">Triage unavailable.</p>
                    )}
                  </article>

                  <article className="record-card">
                    <h3>Log Analysis Agent (M2.2)</h3>
                    {logAnalysis ? (
                      <>
                        <div className="record-meta">
                          <span className="neutral-pill">
                            Stack Trace: {logAnalysis.has_stack_trace ? "Detected" : "None"}
                          </span>
                          {logAnalysis.exception_type && (
                            <code className="ex-chip">{logAnalysis.exception_type}</code>
                          )}
                        </div>
                        <p className="record-desc">
                          {fp
                            ? `${fp.class_name || ""} -> ${fp.method_name || ""} (${fp.file_name || "?"}:${fp.line_number ?? "?"})`
                            : "No failure frame extracted."}
                        </p>
                        {logAnalysis.runtime_clues?.length > 0 && (
                          <p className="record-desc">
                            Clues: {logAnalysis.runtime_clues.join(", ")}
                          </p>
                        )}
                      </>
                    ) : (
                      <p className="empty-state">Log analysis unavailable.</p>
                    )}
                  </article>
                </div>

                {renderM3Cards(latestBugContext, latestBugContext.bug_id)}
              </section>
            )}
          </>
        )}

        {activeTab === "search" && (
          <div className="panel">
            <div className="panel-header">
              <h2>Semantic Historical Defect Retrieval</h2>
              <p>Queries the 5,000-record Eclipse Bugzilla FAISS index via all-MiniLM-L6-v2 embeddings.</p>
            </div>

            <div className="search-row">
              <input
                type="text"
                placeholder="Enter defect symptom or exception (e.g., ConcurrentModificationException in JDT)..."
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && runRagSearch()}
              />
              <button
                className="primary-btn"
                onClick={() => runRagSearch()}
                disabled={searching}
              >
                {searching ? "Searching..." : "Retrieve Matches"}
              </button>
            </div>

            <div className="results-stack">
              {similarUnavailable ? (
                <div className="banner error">
                  FAISS index is unavailable in this Python 3.15 environment (HTTP 503). M2 triage &amp; log analysis still work.
                </div>
              ) : similarHits.length === 0 ? (
                <p className="empty-state">
                  Enter a query above to retrieve the Top-5 semantically similar historical defects.
                </p>
              ) : (
                similarHits.map((hit) => (
                  <article key={hit.chunk_id} className="record-card">
                    <div className="record-meta">
                      <span className="bug-tag">{hit.original_bug_id}</span>
                      <span className="gold-pill">
                        Similarity: {(hit.similarity_score * 100).toFixed(1)}%
                      </span>
                      <span className="neutral-pill">{hit.resolution}</span>
                      <span className="neutral-pill">{hit.component}</span>
                    </div>
                    <pre className="record-body">{hit.content}</pre>
                  </article>
                ))
              )}
            </div>
          </div>
        )}

        {activeTab === "queue" && (
          <div className="panel">
            <div className="panel-header">
              <h2>Persisted Defect Queue (SQLite)</h2>
              <p>Validated submissions with Milestone 2 triage/log-analysis &amp; Milestone 3 diagnosis persistence.</p>
            </div>

            {bugs.length === 0 ? (
              <p className="empty-state">No defect reports submitted yet.</p>
            ) : (
              <div className="results-stack">
                {bugs.map((bug) => (
                  <article key={bug.bug_id} className="record-card">
                    <div className="record-meta">
                      <span className="bug-tag">{bug.bug_id}</span>
                      <strong>{bug.title}</strong>
                      <span className="neutral-pill">{bug.component}</span>
                      <span className="gold-pill">{bug.status}</span>
                      {bug.bug_context?.orchestration_status && (
                        <span className="neutral-pill">
                          M2: {bug.bug_context.orchestration_status}
                        </span>
                      )}
                    </div>
                    <p className="record-desc">{bug.description}</p>
                    {bug.detected_exceptions?.length > 0 && (
                      <div className="exception-row">
                        <span>Detected Exceptions: </span>
                        {bug.detected_exceptions.map((ex) => (
                          <code key={ex} className="ex-chip">{ex}</code>
                        ))}
                      </div>
                    )}
                    {renderM3Cards(bug.bug_context, bug.bug_id)}
                  </article>
                ))}
              </div>
            )}
          </div>
        )}
      </main>
    </div>
  );
}