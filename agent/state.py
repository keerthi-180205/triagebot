"""Shared state passed between nodes in the LangGraph triage workflow."""

from typing import Any, NotRequired, TypedDict

from agent.schemas import Classification, Decision
from retrieval.search import SearchResult


class TriageState(TypedDict):
    """State for one issue triage run.

    Input fields are set before invoking the graph; each node fills in its own output field.
    """

    # Required inputs (set by the worker before calling graph.ainvoke)
    run_id: int
    repo: str
    issue_number: int
    installation_id: int
    title: str
    body: str
    created_at: str
    classification: NotRequired[Classification]
    chunks: NotRequired[list[SearchResult]]
    past_issues: NotRequired[list[dict[str, Any]]]
    decision: NotRequired[Decision]
    result: NotRequired[dict[str, Any]]
