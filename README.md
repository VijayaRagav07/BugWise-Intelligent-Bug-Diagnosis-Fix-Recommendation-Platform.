# BugWise — Autonomous Defect Intelligence System

**Infosys Springboard Virtual Internship Program**

An AI-powered software debugging and defect intelligence platform designed to automate defect ingestion, pre-storage sanitization, component triage, stack-trace and log analysis, semantic historical defect retrieval, root-cause synthesis, fix recommendations, SHA-256 deduplicated knowledge-base (KB) growth, and pattern analytics.

---

## Project Overview

Manual bug triage and software debugging require engineers to sift through unstructured bug descriptions, multi-line Java stack traces, application logs, and thousands of historical issue records to determine whether a defect is a duplicate, a regression, or a new failure mode.

**BugWise** streamlines this workflow with a decoupled React + Vite workspace backed by a FastAPI orchestration layer, SQLite persistence, and a dual-mode Retrieval-Augmented Generation (RAG) knowledge base seeded with Eclipse Bugzilla records.

### Objectives

- Automate initial defect classification and routing across software components (such as `JDT / Core`, `Core / Resources`, `UI / Workbench`, and `Debug / Core`).
- Support dual-mode bug ingestion via direct structured text submission and diagnostic log/stack-trace file uploads (`.log`, `.txt`, `.json`, `.stacktrace`).
- Scrub sensitive tokens, IP addresses, and ANSI escape codes before persisting defect records or attachments.
- Construct a historical defect knowledge base seeded with Eclipse Bugzilla records (`5,000` processed records).
- Apply dense sentence embeddings and cosine similarity search (with a CPU-friendly SQLite/JSONL fallback) to retrieve related historical bugs and approved fixes.
- Parse stack traces, error logs, and runtime environment metadata (`OS`, `JDK/Runtime`) to isolate exception signatures and failure points.
- Orchestrate specialized diagnostic agents to synthesize probable root causes and actionable fix recommendations.
- Support controlled KB growth with SHA-256 deduplication, multi-filter pattern analytics, and automated end-to-end validation.

---

## System Architecture

The platform separates the full-bleed React + Vite client workspace from a FastAPI orchestration service, SQLite storage, an analytics engine, and a dual-mode retrieval layer.

### High-Level Architecture

```mermaid
flowchart TD
    A["Developer / Operator"] --> B["React + Vite Workspace (Frontend/src/App.jsx)"]
    B --> C["FastAPI Bug Router (Backend/routes/bugs.py)"]
    C --> D["Validation & Scrubbing (Backend/schemas.py)"]
    D --> E["SQLite Store (Backend/data/defects.db)"]

    C --> F["Multi-Agent Orchestrator (Backend/agents/orchestrator.py)"]
    F --> G["Triage & Component Agent"]
    F --> H["Stack Trace & Log Analysis Agent"]
    F --> I["Root Cause Agent (Backend/agents/root_cause_agent.py)"]
    F --> J["Fix Agent (Backend/agents/fix_agent.py)"]

    K["Eclipse Bugzilla Dataset (5,000 processed records)"] --> L["Chunking (Backend/kb/chunking.py)"]
    L --> M["Index Builder (Backend/kb/build_index.py)"]
    M --> N["Dual-Mode Retriever (Backend/kb/retriever.py)"]
    N --> O["FAISS Index (Python 3.12 / Optional)"]
    N --> P["SQLite / JSONL Fallback & KB Ledger (kb_growth_records.jsonl)"]

    C --> Q["Analytics Engine (Backend/analytics.py)"]
    Q --> E

    C --> R["Resolve & Index Pipeline (SHA-256 Dedup)"]
    R --> E
    R --> P
    R -.-> O
```

### Codebase Mapping

| Component | Module Path | Responsibility |
| :--- | :--- | :--- |
| Frontend Workspace | `Frontend/src/App.jsx` | Full-bleed master-detail queue, intake form, similarity search, KB resolution controls, and analytics view |
| Styling & Theme | `Frontend/src/App.css`, `Frontend/src/index.css` | Edge-to-edge layout reset and Aubergine Ash & Silver Leaf CSS tokens |
| FastAPI Application | `Backend/main.py` | Initializes the FastAPI server, CORS middleware, DB bootstrap, and router mounting |
| Bug & M4 Routes | `Backend/routes/bugs.py` | Ingestion, listing, diagnosis, similarity search, analytics, and KB growth endpoints |
| Data Validation | `Backend/schemas.py` | Defines Pydantic models for submissions, `BugContext`, diagnostics, analytics, and KB resolution |
| Relational Persistence | `Backend/database.py` | Manages SQLite connections, migrations, safe JSON parsing, and CRUD against `Backend/data/defects.db` |
| Multi-Agent Orchestrator | `Backend/agents/orchestrator.py` | Coordinates M2 (triage/log analysis) and M3 (root cause/fix recommendation) flows with fault isolation |
| Root Cause Agent | `Backend/agents/root_cause_agent.py` | Synthesizes fault categories, probable root causes, and primary locations from retrieved evidence |
| Fix Recommendation Agent | `Backend/agents/fix_agent.py` | Generates concise fix summaries and ordered remediation steps |
| Analytics Engine | `Backend/analytics.py` | Aggregates severities, priorities, components, exceptions, fault categories, time series, and clusters |
| Text Chunking Engine | `Backend/kb/chunking.py` | Splits Eclipse Bugzilla descriptions and stack traces into metadata-anchored chunks |
| Index Builder | `Backend/kb/build_index.py` | Processes raw datasets, generates embeddings, and writes artifacts to `Backend/data/processed/` |
| Semantic Retriever | `Backend/kb/retriever.py` | Executes dual-mode Top-$k$ retrieval (FAISS when available, SQLite/JSONL fallback otherwise) and KB append |
| Validation Harness | `Backend/tests/run_m4_validation.py` | Runs end-to-end 5-bug submission, diagnosis, schema validation, and latency reporting |

### Specialized AI Agents

1. **Triage & Component Agent:** Examines incoming bug titles, descriptions, and environment strings to classify severity, priority, and target component routing with confidence scores.
2. **Stack Trace & Log Analysis Agent:** Parses raw Java stack traces and uploaded error logs in `Backend/data/uploads/` to isolate primary exception classes, failure frames, and runtime clues.
3. **Duplicate & Historical Retrieval Layer:** Queries `Backend/kb/retriever.py` across Eclipse Bugzilla records and approved KB growth entries to surface related defects.
4. **Root Cause Analysis Agent:** Cross-references incoming failure signatures with retrieved historical matches to identify likely code, dependency, or configuration causes.
5. **Remediation & Fix Recommendation Agent:** Synthesizes historical resolutions and root-cause context into targeted patches, guards, or diagnostic workarounds.

---

## Technology Stack

| Concern | Selection | Why It Fits |
| :--- | :--- | :--- |
| Frontend | React + Vite | Full-bleed workspace (`Frontend/src/App.jsx`) with fast HMR and production bundling |
| Styling | CSS Custom Properties (`App.css`, `index.css`) | Full-viewport layout and **Aubergine Ash & Silver Leaf** design tokens |
| Backend | Python (3.12 / 3.15) + FastAPI + Uvicorn | Typed REST endpoints, async orchestration, and OpenAPI docs at `/docs` |
| Relational Database | SQLite (`Backend/data/defects.db`) | Zero-config local persistence for defects, diagnostic context, and KB approval metadata |
| KB Growth Ledger | JSONL (`Backend/data/processed/kb_growth_records.jsonl`) | Append-only record of verified resolutions with SHA-256 deduplication |
| Vector Index / Retrieval | FAISS (optional) + SQLite/JSONL Fallback | Supports dense similarity on Python 3.12/FAISS environments and CPU-only Python 3.15 fallbacks |
| Embeddings | Sentence Transformers (`all-MiniLM-L6-v2`) | 384-dimensional semantic representations for defect narratives and stack frames |
| LLM | Google Gemini API | Natural-language reasoning for triage, root-cause synthesis, and fix recommendations |
| Validation & Contracts | Pydantic | Strict schema enforcement across ingestion, orchestration, analytics, and KB indexing |
| Data Handling | Pandas, NumPy, Python stdlib (`re`, `hashlib`, `json`, `urllib`) | Dataset normalization, log scrubbing, content hashing, and test harness requests |
| API Documentation & VCS | OpenAPI / Swagger UI, Git & GitHub | Interactive endpoint inspection and milestone-tracked source control |

### Core AI/ML & Systems Concepts

- Natural Language Processing (NLP) & Retrieval-Augmented Generation (RAG)
- Metadata-Anchored Text Chunking & Dense Sentence Embeddings
- Cosine Similarity & Dual-Mode Retrieval (FAISS + Lexical Fallback)
- Deterministic-First Schemas & Fault-Isolated Multi-Agent Orchestration
- Content-Addressed Deduplication (SHA-256) & Pattern Clustering

---

## API Reference

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/` | Root service verification |
| `GET` | `/api/health` | Backend server health check |
| `POST` | `/api/bugs/submit` | Multipart bug ingestion, token/IP/ANSI scrubbing, attachment storage, and M2 triage/log analysis |
| `GET` | `/api/bugs/` | List persisted defects with M2/M3 `bug_context` and KB approval metadata |
| `GET` | `/api/bugs/similar` | Top-$k$ similarity search (`q`, `top_k`) across historical records and KB growth entries |
| `POST` | `/api/bugs/{bug_id}/diagnose` | Execute M3 root-cause and fix recommendation orchestration |
| `GET` | `/api/bugs/analytics` | Filtered defect aggregations, time-series points, and lexical clusters |
| `POST` | `/api/bugs/{bug_id}/resolve-and-index` | Mark `RESOLVED`, deduplicate via SHA-256 hash, and append to the KB |

### Analytics Query Filters (`GET /api/bugs/analytics`)

- `component` — substring match on component (for example, `JDT / Core`)
- `severity` — exact severity filter (for example, `HIGH`)
- `priority` — exact priority filter (for example, `P1`, `P2`)
- `exception_type` — substring match across detected exception signatures (for example, `NullPointerException`)
- `date_from` / `date_to` — ISO date range filters (`YYYY-MM-DD`)

---

## Project Development — Milestones 1 to 4

### Milestone 1: Foundation, Bug Submission & Historical Defect Knowledge Base

- **M1.1 — Defect Analysis & Semantic Similarity Study:** Mapped Bugzilla schemas (`bug_id`, `product`, `component`, `op_sys`, `severity`, `short_desc`, `long_desc`) and evaluated L2-normalized cosine similarity over `all-MiniLM-L6-v2` embeddings.
- **M1.2 — Architecture & Data Model:** Established the decoupled `Frontend/` and `Backend/` layout, Pydantic schemas, and chunk metadata contracts.
- **M1.3 — Bug Submission Module:** Built intake forms, file upload storage in `Backend/data/uploads/`, and initial REST endpoints.
- **M1.4 — Historical Defect Knowledge Base:** Chunked and indexed `5,000` Eclipse Bugzilla records (`384` dimensions) into `Backend/data/processed/`.

### Milestone 2: Automated Triage, Log Analysis & Orchestration

- **Deterministic-First Schemas:** Enforced Pydantic validation for `triage`, `log_analysis`, and `BugContext` so downstream UI rendering stays predictable.
- **Hybrid Log & Stack-Trace Parsing:** Extracted exception classes, failure frames (`class`, `method`, `file`, `line`), and runtime clues.
- **Concurrent Orchestration:** Merged triage and log-analysis outputs cleanly with graceful error handling.

### Milestone 3: Root Cause Synthesis & Fix Recommendations

- **Diagnostic Agents:** Added `Backend/agents/root_cause_agent.py` and `Backend/agents/fix_agent.py` wired to `POST /api/bugs/{bug_id}/diagnose`.
- **Grounded Remediation:** Returned fault categories, confidence scores, primary locations, fix summaries, and ordered steps.

### Milestone 4: Analytics, KB Growth, Validation & Full-Bleed UI

- **M4.1 — Defect Pattern Analytics:** Implemented column-safe SQLite aggregation and clustering in `Backend/analytics.py` behind `GET /api/bugs/analytics`.
- **M4.2 — Controlled KB Growth:** Added `POST /api/bugs/{bug_id}/resolve-and-index` with SHA-256 content hashing, deduplication (`deduplicated: true/false`), append to `Backend/data/processed/kb_growth_records.jsonl`, and optional FAISS append.
- **M4.3 — Validation Harness:** Added `Backend/tests/run_m4_validation.py` to exercise ingestion, diagnosis, schema checks, and latency percentiles (`p50`, `p95`).
- **M4.4 — Full-Bleed Workspace & Docs:** Refactored `Frontend/src/App.jsx`, `Frontend/src/App.css`, and `Frontend/src/index.css` into an edge-to-edge left-nav workspace using the **Aubergine Ash & Silver Leaf** palette.

---

## Dual-Mode Retrieval & Knowledge Base Growth

- **FAISS Mode (Python 3.12 / Optional):** Uses dense cosine similarity search against prebuilt index artifacts in `Backend/data/processed/`.
- **CPU / Runtime Fallback (Python 3.15):** Automatically falls back to SQLite and JSONL token scoring when FAISS is unavailable on CPU-only machines.
- **Deduplicated Growth Flow:** `POST /api/bugs/{bug_id}/resolve-and-index` hashes the normalized defect summary, component, root cause, and confirmed fix with SHA-256 before appending to `kb_growth_records.jsonl`.

---

## End-to-End Validation Summary (M4)

Run the validation harness against a live backend:

```powershell
cd Backend
.\.venv\Scripts\python.exe tests\run_m4_validation.py
```

Latest recorded output (`Backend/tests/m4_validation_report.json`):

- **Median Latency (`p50_sec`):** `7.24s`
- **Tail Latency (`p95_sec`):** `10.81s`
- **Total Bugs (`analytics_total_bugs`):** `16`
- **Run Breakdown:** 3/5 initial `COMPLETE` with `schema_ok: true` (`BUG-C5074FEA`, `BUG-A0F77A53`, `BUG-15EFA0D6`); 2/5 (`BUG-C0664FD2`, `BUG-3E23D9C6`) returned `FAILED` during the burst run and can be retried via `POST /api/bugs/{bug_id}/diagnose`.

---

## UI Design Tokens (Aubergine Ash & Silver Leaf)

| Variable | Hex | Role |
| :--- | :--- | :--- |
| `--bg` | `#E5E2E8` | Full-bleed page canvas |
| `--surface` | `#F2EFF5` | Top bar, left rail, and primary cards |
| `--surface-muted` | `#E8E4EC` | Inset diagnostic blocks, inputs, and queue rows |
| `--ink` | `#1C1624` | Primary typography |
| `--primary` | `#4C3566` | Primary actions, active nav state, and metric bars |
| `--primary-tint` | `#E3DBED` | Selected queue rows, callouts, and accent pills |

---

## Environment Variables

### Backend (`Backend/.env` — never commit)

- Configure LLM and embedding provider credentials in your environment.
- Default local paths: `Backend/data/defects.db`, `Backend/data/uploads/`, and `Backend/data/processed/kb_growth_records.jsonl`.

### Frontend (`Frontend/.env` or build-time environment)

| Variable | Default | Description |
| :--- | :--- | :--- |
| `VITE_API_BASE_URL` | `http://127.0.0.1:8000/api/bugs` | Base URL for all FastAPI bug, diagnosis, retrieval, and analytics requests |

---

## Overall System Workflow

1. **Bug Submission:** Developer enters `title`, `component`, `environment`, `description`, `stack_trace`, or attaches diagnostic files in `Frontend/src/App.jsx`.
2. **API Dispatch & Scrubbing:** Frontend sends `multipart/form-data` to `POST /api/bugs/submit`, where tokens, IPs, and ANSI codes are scrubbed and files are saved under `Backend/data/uploads/`.
3. **Storage & M2 Orchestration:** The record is saved to SQLite (`Backend/data/defects.db`) and runs triage plus log analysis.
4. **Historical Retrieval:** `Backend/kb/retriever.py` searches the Eclipse Bugzilla corpus and approved KB growth ledger for relevant matches.
5. **M3 Diagnosis:** `POST /api/bugs/{bug_id}/diagnose` runs root-cause synthesis and fix recommendations, persisting results in `bug_context`.
6. **Resolution & KB Growth:** Engineers confirm the fix via `POST /api/bugs/{bug_id}/resolve-and-index`, deduplicating with SHA-256 and appending to `kb_growth_records.jsonl`.
7. **Pattern Analytics:** `GET /api/bugs/analytics` aggregates counts, time series, and clusters across filtered defect records.

---

## Quick Start & Deployment

### 1. Backend Setup

```bash
cd Backend
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --host 127.0.0.1 --port 8000
```

Optional index build (when FAISS and embedding dependencies are installed in your runtime):

```bash
python -m kb.build_index
```

### 2. Frontend Setup & Production Build

```bash
cd Frontend
npm install
npm run dev
```

For production deployment:

```bash
VITE_API_BASE_URL=https://your-api-host/api/bugs npm run build
```

Serve `Frontend/dist/` behind a static host or reverse proxy forwarding API traffic to Uvicorn, and keep `Backend/data/` on persistent storage.

### 3. Troubleshooting Notes

- **Transient `WinError 10054` during batch scripts:** Use `Connection: close` with retry/backoff in client harnesses and re-run `POST /api/bugs/{bug_id}/diagnose` on any `FAILED` items.
- **GitHub push size limits (`GH001`):** Exclude raw datasets larger than 100 MB (such as oversized Eclipse Bugzilla CSV/TXT dumps) in `.gitignore`, and never commit `Backend/.env`.

---

## Repository Structure

```text
BugWise-Platform/
├── Backend/
│   ├── agents/
│   │   ├── orchestrator.py                      # M2/M3 multi-agent orchestration
│   │   ├── root_cause_agent.py                  # Root-cause synthesis agent
│   │   └── fix_agent.py                         # Fix recommendation agent
│   ├── data/
│   │   ├── processed/                           # Index artifacts & kb_growth_records.jsonl
│   │   ├── raw/                                 # Raw historical defect datasets
│   │   ├── uploads/                             # Scrubbed uploaded diagnostics
│   │   └── defects.db                           # SQLite database for defect records
│   ├── kb/
│   │   ├── build_index.py                       # Offline ingestion, embedding & index builder
│   │   ├── chunking.py                          # Metadata-anchored text & trace chunker
│   │   └── retriever.py                         # Dual-mode similarity search & KB append
│   ├── routes/
│   │   └── bugs.py                              # REST endpoints (/api/bugs/*)
│   ├── tests/
│   │   ├── run_m4_validation.py                 # End-to-end M4 validation harness
│   │   └── m4_validation_report.json            # Recorded latency & schema report
│   ├── analytics.py                             # Pattern analytics & clustering engine
│   ├── database.py                              # SQLite session, migrations & helpers
│   ├── main.py                                  # FastAPI entry point
│   ├── schemas.py                               # Pydantic contracts
│   └── requirements.txt                         # Python dependencies
├── Docs/                                        # Supporting architecture & milestone docs
├── Frontend/
│   ├── public/                                  # Static assets
│   ├── src/
│   │   ├── assets/                              # UI icons & media
│   │   ├── App.css                              # Component styles & Aubergine Ash tokens
│   │   ├── App.jsx                              # Full-bleed defect intelligence workspace
│   │   ├── index.css                            # Edge-to-edge global stylesheet
│   │   └── main.jsx                             # React DOM entry point
│   ├── index.html                               # HTML template
│   ├── package.json                             # Frontend dependencies & scripts
│   └── vite.config.js                           # Vite bundler configuration
├── .gitignore                                   # Git ignore rules
├── LICENSE                                      # Repository license
└── README.md                                    # Project documentation
```