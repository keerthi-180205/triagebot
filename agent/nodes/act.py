"""Act node: validate the LLM decision and post labels and a comment to GitHub."""

from typing import Any

from agent.limits import cap_comment, filter_valid_files, neutralize_mentions
from agent.state import TriageState


async def act(state: TriageState, deps: Any) -> dict[str, Any]:
    """Sanitize the decision and apply labels/comment via `deps.post_comment_and_labels`."""
    classification = state["classification"]
    decision = state["decision"]
    labels = [classification.category.value]
    retrieved_paths = {chunk.path for chunk in state.get("chunks", [])}
    valid_files = filter_valid_files(decision.files, retrieved_paths)
    if decision.action == "label_only":
        comment = ""
    else:
        comment = cap_comment(neutralize_mentions(decision.comment))
    outcome = await deps.post_comment_and_labels(
        state["installation_id"],
        state["repo"],
        state["issue_number"],
        state["run_id"],
        labels,
        comment,
    )
    return {"result": {**outcome, "valid_files": valid_files, "action": decision.action}}
