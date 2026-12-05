"""Decide node: choose an action and draft a reply using classification and retrieved context."""

from pathlib import Path
from typing import Any

from agent.limits import wrap_untrusted
from agent.schemas import Decision
from agent.state import TriageState

PROMPT_PATH = Path(__file__).resolve().parents[1] / "prompts" / "decide.md"


def format_chunks(state: TriageState) -> str:
    """Format retrieved SearchResult chunks as readable text for the prompt."""
    chunks = state.get("chunks", [])
    if not chunks:
        return "None"
    formated_chunks = []
    for c in chunks:
        formated_chunks.append(f"{c.path}:{c.start_line}-{c.end_line}\n{c.content}")

    return "\n\n---\n\n".join(formated_chunks)


def format_past_issues(state: TriageState) -> str:
    """Format retrieved past issues as short bullet lines."""
    issues = state.get("past_issues", [])
    if not issues:
        return "None"
    return "\n".join(f"#{i['number']} [{i['state']}] {i['title']}" for i in issues)


def build_user_message(state: TriageState) -> str:
    """Build the tagged user prompt with classification, issue, chunks, and past issues."""
    classification = state["classification"]
    title = wrap_untrusted("issue_title", state["title"])
    body = wrap_untrusted("issue_body", state["body"])
    chunks = wrap_untrusted("code_chunks", format_chunks(state))
    past_issues = wrap_untrusted("past_issues", format_past_issues(state))
    summary = f"Category: {classification.category.value}\nReason: {classification.reason}"
    return f"{summary}\n\n{title}\n\n{body}\n\n{chunks}\n\n{past_issues}"


async def decide(state: TriageState, deps: Any) -> dict[str, Any]:
    """Call the LLM with Decision schema and return `{"decision": result}`."""
    system = PROMPT_PATH.read_text(encoding="utf-8")
    user = build_user_message(state)
    result, usage, model = await deps.llm.structured(system=system, user=user, schema=Decision)
    if hasattr(deps, "record_usage"):
        deps.record_usage(usage, model)
    return {"decision": result}
