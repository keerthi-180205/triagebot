"""Classify node: label the incoming GitHub issue using Gemini."""

from pathlib import Path
from typing import Any

from agent.limits import wrap_untrusted
from agent.schemas import Classification
from agent.state import TriageState

PROMPT_PATH = Path(__file__).resolve().parents[1] / "prompts" / "classify.md"


def build_user_message(state: TriageState) -> str:
    """Wrap the untrusted issue title and body in tags for the LLM."""
    issue_title = wrap_untrusted("issue_title", state["title"])
    issue_body = wrap_untrusted("issue_body", state["body"])
    return f"{issue_title}\n\n{issue_body}"


async def classify(state: TriageState, deps: Any) -> dict[str, Any]:
    """Call the LLM with Classification schema and return `{"classification": result}`."""
    system_prompt = PROMPT_PATH.read_text(encoding="utf-8").replace("{repo}", state["repo"])
    user = build_user_message(state)
    result, usage, model = await deps.llm.structured(
        system=system_prompt, user=user, schema=Classification
    )
    if hasattr(deps, "record_usage"):
        deps.record_usage(usage, model)
    return {"classification": result}
