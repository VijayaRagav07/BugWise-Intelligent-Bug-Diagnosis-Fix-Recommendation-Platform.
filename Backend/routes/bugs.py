import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, List, Optional

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile

from agents.orchestrator import orchestrate_m2, orchestrate_m3
from database import get_connection
from kb.retriever import DefectRetriever
from schemas import BugSubmissionResponse, SimilarBugHit

router = APIRouter(prefix="/api/bugs", tags=["Bugs & RAG Retrieval"])

UPLOAD_DIR = Path(__file__).resolve().parent.parent / "data" / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_EXTENSIONS = {".log", ".txt", ".json", ".stacktrace"}
MAX_FILE_SIZE = 5 * 1024 * 1024  # 5 MB

try:
    retriever: Optional[DefectRetriever] = DefectRetriever()
except Exception:
    retriever = None


def scrub_sensitive_info(text: str) -> str:
    if not text:
        return ""
    text = re.sub(r"\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])", "", text)
    text = re.sub(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", "[REDACTED_IP]", text)
    text = re.sub(
        r"(?i)(api[_-]?key|token|password|secret)\s*[:=]\s*\S+",
        r"\1=[REDACTED]",
        text,
    )
    return text.strip()


def extract_exceptions(text: str) -> List[str]:
    matches = re.findall(r"\b([a-zA-Z0-9_$.]+(?:Exception|Error|Fault))\b", text)
    return sorted(list(set(matches)))


@router.post("/submit", response_model=BugSubmissionResponse, status_code=201)
async def submit_bug_report(
    title: str = Form(...),
    description: str = Form(...),
    stack_trace: str = Form(""),
    environment: str = Form("Unknown"),
    component: str = Form("General"),
    files: Optional[List[Any]] = File(default=None),
):
    if len(title.strip()) < 5:
        raise HTTPException(status_code=400, detail="Title must be at least 5 characters.")
    if len(description.strip()) < 10:
        raise HTTPException(status_code=400, detail="Description must be at least 10 characters.")

    clean_title = scrub_sensitive_info(title)
    clean_desc = scrub_sensitive_info(description)
    clean_trace = scrub_sensitive_info(stack_trace)

    combined_logs = f"{clean_desc}\n{clean_trace}"
    saved_files: List[str] = []
    extracted_attachments: List[str] = []

    if files:
        for upload in files:
            if not isinstance(upload, UploadFile) or not upload.filename:
                continue
            ext = Path(upload.filename).suffix.lower()
            if ext not in ALLOWED_EXTENSIONS:
                raise HTTPException(status_code=400, detail=f"Unsupported file format: {ext}")

            raw_bytes = await upload.read()
            if len(raw_bytes) > MAX_FILE_SIZE:
                raise HTTPException(
                    status_code=400, detail=f"File '{upload.filename}' exceeds 5MB."
                )

            decoded = scrub_sensitive_info(raw_bytes.decode("utf-8", errors="replace"))
            extracted_attachments.append(decoded)
            combined_logs += f"\n{decoded}"

            stored_name = f"{uuid.uuid4().hex[:8]}_{Path(upload.filename).name}"
            (UPLOAD_DIR / stored_name).write_text(decoded, encoding="utf-8")
            saved_files.append(stored_name)

    bug_id = f"BUG-{uuid.uuid4().hex[:8].upper()}"
    created_at = datetime.now(timezone.utc).isoformat()
    exceptions = extract_exceptions(combined_logs)

    bug_context = await orchestrate_m2(
        bug_id=bug_id,
        title=clean_title,
        description=clean_desc,
        user_component=component.strip(),
        environment=environment.strip(),
        stack_trace=clean_trace,
        attachments_text=extracted_attachments,
    )

    log_analysis = getattr(bug_context, "log_analysis", None)
    if log_analysis and getattr(log_analysis, "exception_type", None):
        if log_analysis.exception_type not in exceptions:
            exceptions.append(log_analysis.exception_type)
            exceptions = sorted(exceptions)

    triage = getattr(bug_context, "triage", None)
    triage_json = triage.model_dump_json() if triage and hasattr(triage, "model_dump_json") else None
    log_analysis_json = (
        log_analysis.model_dump_json()
        if log_analysis and hasattr(log_analysis, "model_dump_json")
        else None
    )
    orch_status = getattr(bug_context, "orchestration_status", "COMPLETE")
    errors = getattr(bug_context, "errors", [])
    record_status = "TRIAGED" if orch_status != "FAILED" else "SUBMITTED"

    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO bug_submissions (
                bug_id, title, description, stack_trace, environment,
                component, uploaded_files, detected_exceptions, status, created_at,
                triage_json, log_analysis_json, orchestration_status, agent_errors_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                bug_id,
                clean_title,
                clean_desc,
                clean_trace,
                environment.strip(),
                component.strip(),
                json.dumps(saved_files),
                json.dumps(exceptions),
                record_status,
                created_at,
                triage_json,
                log_analysis_json,
                orch_status,
                json.dumps(errors),
            ),
        )
        conn.commit()

    payload = bug_context.model_dump() if hasattr(bug_context, "model_dump") else bug_context

    return BugSubmissionResponse(
        bug_id=bug_id,
        title=clean_title,
        description=clean_desc,
        stack_trace=clean_trace,
        environment=environment.strip(),
        component=component.strip(),
        uploaded_files=saved_files,
        detected_exceptions=exceptions,
        status=record_status,
        created_at=created_at,
        bug_context=payload,
    )


@router.get("/", response_model=List[BugSubmissionResponse])
def list_bugs():
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM bug_submissions ORDER BY created_at DESC").fetchall()
        results: List[BugSubmissionResponse] = []
        for r in rows:
            raw_exc = r["detected_exceptions"]
            if isinstance(raw_exc, list):
                exceptions = raw_exc
            else:
                try:
                    exceptions = json.loads(raw_exc or "[]")
                except Exception:
                    exceptions = []

            triage = json.loads(r["triage_json"]) if r["triage_json"] else None
            log_analysis = (
                json.loads(r["log_analysis_json"]) if r["log_analysis_json"] else None
            )
            errors = json.loads(r["agent_errors_json"] or "[]")
            root_cause = (
                json.loads(r["root_cause_json"])
                if "root_cause_json" in r.keys() and r["root_cause_json"]
                else None
            )
            fix_rec = (
                json.loads(r["fix_recommendation_json"])
                if "fix_recommendation_json" in r.keys() and r["fix_recommendation_json"]
                else None
            )
            m3_status = r["m3_status"] if "m3_status" in r.keys() else None

            bug_context = None
            if triage or log_analysis or r["orchestration_status"] or root_cause or fix_rec:
                bug_context = {
                    "bug_id": r["bug_id"],
                    "orchestration_status": r["orchestration_status"] or "COMPLETE",
                    "triage": triage,
                    "log_analysis": log_analysis,
                    "errors": errors,
                    "m3_status": m3_status,
                    "root_cause": root_cause,
                    "fix_recommendation": fix_rec,
                }

            results.append(
                BugSubmissionResponse(
                    bug_id=r["bug_id"],
                    title=r["title"],
                    description=r["description"],
                    stack_trace=r["stack_trace"] or "",
                    environment=r["environment"] or "Unknown",
                    component=r["component"] or "General",
                    uploaded_files=json.loads(r["uploaded_files"] or "[]"),
                    detected_exceptions=exceptions,
                    status=r["status"],
                    created_at=r["created_at"],
                    bug_context=bug_context,
                )
            )
        return results


@router.post("/{bug_id}/diagnose")
async def diagnose_bug_m3(bug_id: str):
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM bug_submissions WHERE bug_id = ?", (bug_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail=f"Bug '{bug_id}' not found.")

    similar_hits: list[dict] = []
    if retriever is not None and getattr(retriever, "available", False):
        query = f"{row['title']} {row['description']}".strip()
        if len(query) >= 5:
            try:
                similar_hits = retriever.search(query, top_k=3)
            except Exception:
                similar_hits = []

    result = await orchestrate_m3(row=row, similar_hits=similar_hits)

    with get_connection() as conn:
        conn.execute(
            """
            UPDATE bug_submissions
            SET root_cause_json = ?, fix_recommendation_json = ?, m3_status = ?
            WHERE bug_id = ?
            """,
            (
                json.dumps(result["root_cause"]) if result["root_cause"] else None,
                json.dumps(result["fix_recommendation"]) if result["fix_recommendation"] else None,
                result["m3_status"],
                bug_id,
            ),
        )
        conn.commit()

    return result



@router.get("/similar", response_model=List[SimilarBugHit])
def search_similar_historical_bugs(
    q: str = Query(..., min_length=5, description="Bug symptom or stack trace query"),
    top_k: int = Query(5, ge=1, le=20),
):
    if retriever is not None and getattr(retriever, "available", False):
        return retriever.search(q, top_k=top_k)

    tokens = [t.lower() for t in re.findall(r"[a-zA-Z0-9_$.]{3,}", q)]
    if not tokens:
        return []

    with get_connection() as conn:
        rows = conn.execute(
            "SELECT bug_id, title, description, component, status FROM bug_submissions"
        ).fetchall()

    scored: List[SimilarBugHit] = []
    for r in rows:
        haystack = f"{r['title']} {r['description']} {r['component']}".lower()
        hits = sum(1 for t in set(tokens) if t in haystack)
        if hits == 0:
            continue
        score = round(min(0.99, hits / max(len(set(tokens)), 1)), 3)
        scored.append(
            SimilarBugHit(
                chunk_id=f"sqlite-{r['bug_id']}",
                original_bug_id=r["bug_id"],
                chunk_type="submission",
                content=f"{r['title']}\n\n{r['description']}",
                product="BugWise",
                component=r["component"] or "General",
                resolution=r["status"] or "SUBMITTED",
                duplicate_of=None,
                similarity_score=score,
            )
        )

    scored.sort(key=lambda x: x.similarity_score, reverse=True)
    return scored[:top_k]