import inspect
import json
from typing import Any, List, Optional

from agents.fix_agent import run_fix_agent
from agents.root_cause_agent import run_root_cause_agent
from agents.schemas import (
    BugContext,
    FixRecommendationOutput,
    LogAnalysisOutput,
    RootCauseOutput,
    TriageOutput,
)

try:
    from agents.triage_agent import run_triage_agent  # type: ignore
except Exception:
    run_triage_agent = None  # type: ignore

try:
    from agents.log_analysis_agent import run_log_analysis_agent  # type: ignore
except Exception:
    run_log_analysis_agent = None  # type: ignore


async def _invoke_agent(fn: Any, **kwargs: Any) -> Any:
    sig = inspect.signature(fn)
    params = sig.parameters
    accepts_var_kw = any(
        p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()
    )
    filtered = (
        kwargs if accepts_var_kw else {k: v for k, v in kwargs.items() if k in params}
    )
    result = fn(**filtered)
    if inspect.isawaitable(result):
        return await result
    return result


async def orchestrate_m2(
    bug_id: str,
    title: str,
    description: str,
    user_component: str = "General",
    environment: str = "Unknown",
    stack_trace: str = "",
    attachments_text: Optional[List[str]] = None,
) -> BugContext:
    attachments = attachments_text or []
    combined_logs = "\n".join([stack_trace, *attachments]).strip()
    has_logs = bool(combined_logs)
    errors: List[str] = []

    triage: Optional[TriageOutput] = None
    log_analysis: Optional[LogAnalysisOutput] = None

    if run_triage_agent is not None:
        try:
            raw_triage = await _invoke_agent(
                run_triage_agent,
                bug_id=bug_id,
                title=title,
                description=description,
                user_component=user_component,
                environment=environment,
                stack_trace=stack_trace,
                attachments_text=attachments,
                raw_logs=combined_logs,
            )
            if raw_triage is not None:
                triage = (
                    raw_triage
                    if isinstance(raw_triage, TriageOutput)
                    else TriageOutput.model_validate(raw_triage)
                )
        except Exception as exc:
            errors.append(f"triage_agent: {exc}")

    if run_log_analysis_agent is not None:
        try:
            raw_logs_out = await _invoke_agent(
                run_log_analysis_agent,
                raw_logs=combined_logs,
                bug_id=bug_id,
                title=title,
                description=description,
                stack_trace=stack_trace,
                attachments_text=attachments,
            )
            if raw_logs_out is not None:
                log_analysis = (
                    raw_logs_out
                    if isinstance(raw_logs_out, LogAnalysisOutput)
                    else LogAnalysisOutput.model_validate(raw_logs_out)
                )
        except Exception as exc:
            errors.append(f"log_analysis_agent: {exc}")

    if triage and log_analysis:
        status = "COMPLETE"
    elif triage or log_analysis:
        status = "PARTIAL"
    else:
        status = "FAILED"

    return BugContext(
        bug_id=bug_id,
        title=title,
        user_component=user_component,
        environment=environment,
        description=description,
        has_logs=has_logs,
        triage=triage,
        log_analysis=log_analysis,
        orchestration_status=status,
        errors=errors,
    )


def build_bug_context_from_row(row: Any) -> BugContext:
    triage = (
        TriageOutput.model_validate(json.loads(row["triage_json"]))
        if row["triage_json"]
        else None
    )
    log_analysis = (
        LogAnalysisOutput.model_validate(json.loads(row["log_analysis_json"]))
        if row["log_analysis_json"]
        else None
    )
    errors = json.loads(row["agent_errors_json"] or "[]")
    stack_trace = row["stack_trace"] or ""

    return BugContext(
        bug_id=row["bug_id"],
        title=row["title"],
        user_component=row["component"] or "General",
        environment=row["environment"] or "Unknown",
        description=row["description"],
        has_logs=bool(stack_trace.strip() or (log_analysis and log_analysis.has_stack_trace)),
        triage=triage,
        log_analysis=log_analysis,
        orchestration_status=row["orchestration_status"] or "COMPLETE",
        errors=errors,
    )


async def orchestrate_m3(
    row: Any,
    similar_hits: Optional[List[dict]] = None,
) -> dict[str, Any]:
    bug_context = build_bug_context_from_row(row)
    hits = similar_hits or []
    m3_errors: List[str] = []

    root_cause: Optional[RootCauseOutput] = None
    fix_rec: Optional[FixRecommendationOutput] = None

    try:
        root_cause = await run_root_cause_agent(bug_context=bug_context, similar_hits=hits)
    except Exception as exc:
        m3_errors.append(f"root_cause_agent: {exc}")

    if root_cause is not None:
        try:
            fix_rec = await run_fix_agent(
                bug_context=bug_context,
                root_cause=root_cause,
                similar_hits=hits,
            )
        except Exception as exc:
            m3_errors.append(f"fix_agent: {exc}")
    else:
        m3_errors.append("fix_agent: skipped because root_cause_agent failed")

    if root_cause and fix_rec:
        status = "COMPLETE"
    elif root_cause or fix_rec:
        status = "PARTIAL"
    else:
        status = "FAILED"

    return {
        "bug_id": row["bug_id"],
        "m3_status": status,
        "root_cause": root_cause.model_dump() if root_cause else None,
        "fix_recommendation": fix_rec.model_dump() if fix_rec else None,
        "errors": m3_errors,
    }