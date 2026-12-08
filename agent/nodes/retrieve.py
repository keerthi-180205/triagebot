"""Retrieve node: gather matching code chunks and past issues for non-spam issues."""

from typing import Any

from agent.state import TriageState


async def retrieve(state: TriageState, deps: Any) -> dict[str, Any]:
    """Search code and past issues using the issue title and body."""
    query = f"{state['title']}\n{state['body']}".strip()
    chunks = await deps.search_code(state["repo"], query)
    past_issues = await deps.get_issue_history(
        state["repo"], state["title"], created_before=state.get("created_at")
    )
    # GitHub's search can return the issue being triaged: it is not a past issue.
    past_issues = [i for i in past_issues if i["number"] != state["issue_number"]]
    return {"chunks": chunks, "past_issues": past_issues}
