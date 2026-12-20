import os
from google import genai
from google.genai import types
from agents.schemas import TriageOutput

SYSTEM_PROMPT = """You are a senior Eclipse software triage engineer.
Analyze the submitted bug report and classify it strictly into the provided JSON schema.

Rules:
- severity:
  - Critical: crashes, data loss, security vulnerability, or complete build blocker
  - High: major feature broken, frequent unhandled exception (e.g., NPE in core compiler/UI)
  - Medium: partial degradation, workaround exists, or edge-case failure
  - Low: cosmetic UI issue, minor typo, or enhancement
- priority: P1 (urgent/immediate), P2 (high), P3 (normal), P4 (low)
- affected_component: predict the most accurate component (e.g., JDT / Core, JDT / UI, Platform / UI, Platform / Core, PDE, Equinox)
- agrees_with_user_component: true if your predicted component matches the user-submitted component, else false
- confidence: 0.0 to 1.0 reflecting how clear the report is
- reasoning: 1-2 concise sentences justifying severity, priority, and component
"""


def run_triage_agent(
    title: str,
    description: str,
    user_component: str = "",
    environment: str = "",
    stack_trace: str = "",
) -> TriageOutput:
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

    prompt = f"""Title: {title}
User-submitted Component: {user_component or "Unspecified"}
Environment: {environment or "Unspecified"}
Description:
{description}

Stack Trace / Log Snippet (truncated):
{(stack_trace or "None provided")[:2000]}
"""

    response = client.models.generate_content(
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            response_mime_type="application/json",
            response_schema=TriageOutput,
            temperature=0.1,
        ),
    )
    return TriageOutput.model_validate_json(response.text)