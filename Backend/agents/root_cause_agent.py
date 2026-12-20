import os
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types

from agents.schemas import BugContext, RootCauseOutput

ENV_PATH = Path(__file__).resolve().parents[1] / ".env"
load_dotenv(dotenv_path=ENV_PATH, override=False)

DEFAULT_MODEL = "gemini-3.5-flash-lite"


async def run_root_cause_agent(
    bug_context: BugContext,
    similar_hits: list[dict] | None = None,
) -> RootCauseOutput:
    load_dotenv(dotenv_path=ENV_PATH, override=False)
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise ValueError(f"GEMINI_API_KEY is missing in {ENV_PATH}")

    model_name = os.getenv("GEMINI_MODEL", DEFAULT_MODEL)
    client = genai.Client(api_key=api_key)

    if similar_hits:
        hits_text = "\n\n".join(
            f"- [{h.get('original_bug_id', 'HIST')}] (score {h.get('similarity_score', 0)}): "
            f"{str(h.get('content', ''))[:400]}"
            for h in similar_hits[:3]
        )
    else:
        hits_text = "No historical FAISS matches available (index offline in current Python runtime)."

    prompt = f"""
You are a senior software defect root-cause analyst.
Analyze the bug context below and return a structured RootCauseOutput JSON.

Bug ID: {bug_context.bug_id}
Title: {bug_context.title}
Component: {bug_context.user_component}
Environment: {bug_context.environment}
Description: {bug_context.description}

Triage Output:
{bug_context.triage.model_dump_json(indent=2) if bug_context.triage else "None"}

Log Analysis Output:
{bug_context.log_analysis.model_dump_json(indent=2) if bug_context.log_analysis else "None"}

Historical Similar Defects:
{hits_text}
""".strip()

    response = client.models.generate_content(
        model=model_name,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=RootCauseOutput,
            temperature=0.2,
        ),
    )

    raw_text = (response.text or "").strip()
    if not raw_text:
        raise RuntimeError("Gemini returned an empty response for root_cause_agent.")

    return RootCauseOutput.model_validate_json(raw_text)