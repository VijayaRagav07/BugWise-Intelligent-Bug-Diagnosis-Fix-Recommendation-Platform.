import os
import re
from typing import Optional
from google import genai
from google.genai import types
from agents.schemas import FailurePoint, LogAnalysisOutput

JAVA_FRAME_RE = re.compile(
    r"at\s+([\w.$]+)\.([\w$<>]+)\(([^:()]+)(?::(\d+))?\)"
)
EXCEPTION_RE = re.compile(
    r"(?:Caused by:\s*)?([a-zA-Z0-9_.$]*(?:Exception|Error|Throwable))(?::\s*(.*))?"
)

SYSTEM_PROMPT = """You are a software log and stack-trace analysis agent.
Given raw logs/stack traces and optional regex-extracted hints, produce a structured JSON analysis.

Rules:
- If no stack trace or error log is present, set has_stack_trace=false, failure_point=null, affected_code_path=[], and lower confidence.
- Never invent file names, class names, methods, or line numbers not supported by the input.
- affected_code_path should be ordered from entry/caller down to the failure point (max 10 frames).
"""


def _pre_extract_java_trace(raw_logs: str) -> dict:
    frames = JAVA_FRAME_RE.findall(raw_logs)
    exceptions = EXCEPTION_RE.findall(raw_logs)
    top_frame = None
    if frames:
        cls, method, fname, line = frames[0]
        top_frame = {
            "class_name": cls,
            "method_name": method,
            "file_name": fname,
            "line_number": int(line) if line else None,
        }
    return {
        "frame_count": len(frames),
        "top_frame": top_frame,
        "frames_preview": [
            f"{c}.{m}({f}:{l})" if l else f"{c}.{m}({f})"
            for c, m, f, l in frames[:15]
        ],
        "exceptions_found": [
            f"{exc}: {msg.strip()}" if msg else exc
            for exc, msg in exceptions[:5]
        ],
    }


def run_log_analysis_agent(
    raw_logs: str,
    environment: str = "",
) -> LogAnalysisOutput:
    cleaned = (raw_logs or "").strip()
    if not cleaned:
        return LogAnalysisOutput(
            has_stack_trace=False,
            exception_type=None,
            error_message=None,
            failure_point=None,
            affected_code_path=[],
            runtime_clues=[environment] if environment else [],
            confidence=0.0,
        )

    hints = _pre_extract_java_trace(cleaned)
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

    prompt = f"""Environment: {environment or "Unspecified"}
Regex Hints:
{hints}

Raw Logs / Stack Trace (truncated to 4000 chars):
{cleaned[:4000]}
"""

    response = client.models.generate_content(
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            response_mime_type="application/json",
            response_schema=LogAnalysisOutput,
            temperature=0.0,
        ),
    )
    result = LogAnalysisOutput.model_validate_json(response.text)

    # Deterministic fallback if LLM missed an obvious regex-extracted failure point
    if result.failure_point is None and hints["top_frame"]:
        result.failure_point = FailurePoint(**hints["top_frame"])
        result.has_stack_trace = True

    return result