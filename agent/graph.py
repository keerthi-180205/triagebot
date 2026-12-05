"""LangGraph triage workflow connecting classify, retrieve, decide, and act."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from functools import partial
from typing import Any

from langgraph.graph import END, START, StateGraph

from agent.llm import TokenUsage
from agent.nodes.act import act
from agent.nodes.classify import classify
from agent.nodes.decide import decide
from agent.nodes.retrieve import retrieve
from agent.schemas import Category
from agent.state import TriageState


@dataclass
class AgentDeps:
    """Dependencies injected into graph nodes (real clients in worker, fakes in tests)."""

    llm: Any
    search_code: Callable[..., Awaitable[Any]]
    get_issue_history: Callable[..., Awaitable[Any]]
    post_comment_and_labels: Callable[..., Awaitable[dict[str, Any]]]
    input_tokens: int = 0
    output_tokens: int = 0
    model: str | None = None
    tool_calls: list[dict[str, Any]] = field(default_factory=list)

    def record_usage(self, usage: TokenUsage, model: str) -> None:
        """Accumulate tokens and record the model name across LLM calls."""
        self.input_tokens += usage.input_tokens
        self.output_tokens += usage.output_tokens
        self.model = model


def after_classify(state: TriageState) -> str:
    """Skip retrieval for spam issues; otherwise run retrieve."""
    if state["classification"].category == Category.SPAM:
        return "decide"
    return "retrieve"


def build_graph(deps: AgentDeps):
    """Build and compile the LangGraph triage state machine."""
    graph = StateGraph(TriageState)
    for name, node in [
        ("classify", classify),
        ("retrieve", retrieve),
        ("decide", decide),
        ("act", act),
    ]:
        graph.add_node(name, partial(node, deps=deps))
    graph.add_edge(START, "classify")
    graph.add_conditional_edges("classify", after_classify, ["retrieve", "decide"])
    graph.add_edge("retrieve", "decide")
    graph.add_edge("decide", "act")
    graph.add_edge("act", END)
    return graph.compile()
