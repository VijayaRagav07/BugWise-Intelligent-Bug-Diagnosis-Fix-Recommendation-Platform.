import os
import time
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types

from agents.schemas import BugContext, FixRecommendationOutput, RootCauseOutput

ENV_PATH = Path(__file__).resolve().parents[1] / ".env"
load_dotenv(dotenv_path=ENV_PATH, override=False)

DEFAULT_MODEL = "gemini-3.5-flash-lite"


def _is_retryable_error(exc: Exception) -> bool:
    msg = str(exc)
    return any(token in msg for token in ("503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED"))


async def run_fix_agent(
    bug_context: BugContext,
    root_cause: RootCauseOutput,
    similar_hits: list[dict] | None = None,
) -> FixRecommendationOutput:
    load_dotenv(dotenv_path=ENV_PATH, override=True)
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise ValueError(f"GEMINI_API_KEY is missing in {ENV_PATH}")

    primary_model = os.getenv("GEMINI_MODEL", DEFAULT_MODEL)
    fallback_model = os.getenv("GEMINI_FALLBACK_MODEL", "").strip()
    models_to_try = [primary_model] + (
        [fallback_model] if fallback_model and fallback_model != primary_model else []
    )

    client = genai.Client(api_key=api_key)
    hist_ids = [
        str(h.get("original_bug_id"))
        for h in (similar_hits or [])
        if h.get("original_bug_id")
    ]
    hits_text = (
        "\n".join(
            f"- {h.get('original_bug_id')}: {str(h.get('content', ''))[:350]}"
            for h in (similar_hits or [])[:3]
        )
        or "None (no historical vector hits available)."
    )

    prompt = f"""
You are a staff software engineer providing actionable bug-fix recommendations.
Using the bug context and root cause below, return a structured FixRecommendationOutput JSON.

Bug Title: {bug_context.title}
Component: {bug_context.user_component}
Root Cause Analysis:
{root_cause.model_dump_json(indent=2)}

Historical Resolutions:
{hits_text}

If historical bug IDs exist, cite them in grounded_in_bug_ids ({hist_ids}). Otherwise leave grounded_in_bug_ids empty.
""".strip()

    last_exc: Exception | None = None
    for model_name in models_to_try:
        for attempt in range(3):
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=FixRecommendationOutput,
                        temperature=0.2,
                    ),
                )
                raw_text = (response.text or "").strip()
                if not raw_text:
                    raise RuntimeError("Gemini returned an empty response for fix_agent.")
                return FixRecommendationOutput.model_validate_json(raw_text)
            except Exception as exc:
                last_exc = exc
                if _is_retryable_error(exc) and attempt < 2:
                    time.sleep(2 ** attempt)
                    continue
                break

    assert last_exc is not None
    raise last_exc