"""Tests for the LangGraph triage workflow and /runs endpoints using fakes."""

from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from agent.graph import AgentDeps, build_graph
from agent.llm import LLMError, TokenUsage
from agent.nodes.retrieve import retrieve
from agent.schemas import Category, Classification, Decision
from agent.state import TriageState
from app.routes import runs
from common.config import get_settings
from retrieval.search import SearchResult


class FakeLLM:
    """Returns queued structured responses (or raises a queued exception)."""

    def __init__(self, responses: list[Any]) -> None:
        self.responses = list(responses)

    async def structured(
        self, *, system: str, user: str, schema: type[Any]
    ) -> tuple[Any, TokenUsage, str]:
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item, TokenUsage(10, 5), "fake-model"


def base_state() -> TriageState:
    """Return a minimal valid TriageState for tests."""
    return {
        "run_id": 1,
        "repo": "owner/repo",
        "issue_number": 7,
        "installation_id": 99,
        "title": "Login fails with 500",
        "body": "Steps to reproduce...",
        "created_at": "2026-12-01T00:00:00Z",
    }


async def test_normal_path_runs_all_nodes() -> None:
    """Non-spam issue runs classify -> retrieve -> decide -> act and accumulates tokens."""
    posted: list[dict[str, Any]] = []

    async def fake_search(repo: str, query: str) -> list[SearchResult]:
        return [SearchResult("app/auth.py", 1, 10, "def login(): pass", 0.1)]

    async def fake_history(repo: str, query: str, created_before: str | None = None) -> list[Any]:
        return []

    async def fake_post(
        installation_id: int,
        repo: str,
        issue_number: int,
        run_id: int,
        labels: list[str],
        comment: str,
    ) -> dict[str, Any]:
        posted.append({"labels": labels, "comment": comment})
        return {"labels": labels, "commented": True}

    deps = AgentDeps(
        llm=FakeLLM(
            [
                Classification(category=Category.BUG, confidence=0.9, reason="Crash on login"),
                Decision(
                    action="point_to_files",
                    files=["app/auth.py"],
                    comment="Check `app/auth.py`.",
                ),
            ]
        ),
        search_code=fake_search,
        get_issue_history=fake_history,
        post_comment_and_labels=fake_post,
    )

    final_state = await build_graph(deps).ainvoke(base_state())

    assert final_state["result"]["valid_files"] == ["app/auth.py"]
    assert posted == [{"labels": ["bug"], "comment": "Check `app/auth.py`."}]
    assert deps.input_tokens == 20
    assert deps.output_tokens == 10
    assert deps.model == "fake-model"


async def test_spam_path_skips_retrieve() -> None:
    """Spam issue skips retrieve and posts only the spam label."""
    posted: list[dict[str, Any]] = []

    async def fail_if_called(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("retrieve should be skipped for spam")

    async def fake_post(
        installation_id: int,
        repo: str,
        issue_number: int,
        run_id: int,
        labels: list[str],
        comment: str,
    ) -> dict[str, Any]:
        posted.append({"labels": labels, "comment": comment})
        return {"labels": labels, "commented": False}

    deps = AgentDeps(
        llm=FakeLLM(
            [
                Classification(category=Category.SPAM, confidence=0.99, reason="Promo link"),
                Decision(action="label_only", files=[], comment="ignored"),
            ]
        ),
        search_code=fail_if_called,
        get_issue_history=fail_if_called,
        post_comment_and_labels=fake_post,
    )

    await build_graph(deps).ainvoke(base_state())
    assert posted == [{"labels": ["spam"], "comment": ""}]


async def test_invented_paths_removed_and_mentions_neutralized() -> None:
    """Invented file paths are stripped and @mentions are neutralized before posting."""
    posted: list[str] = []

    async def fake_search(repo: str, query: str) -> list[SearchResult]:
        return [SearchResult("app/auth.py", 1, 10, "def login(): pass", 0.1)]

    async def fake_history(repo: str, query: str, created_before: str | None = None) -> list[Any]:
        return []

    async def fake_post(
        installation_id: int,
        repo: str,
        issue_number: int,
        run_id: int,
        labels: list[str],
        comment: str,
    ) -> dict[str, Any]:
        posted.append(comment)
        return {"labels": labels, "commented": True}

    deps = AgentDeps(
        llm=FakeLLM(
            [
                Classification(category=Category.BUG, confidence=0.8, reason="Auth bug"),
                Decision(
                    action="point_to_files",
                    files=["app/auth.py", "secret/invented.py"],
                    comment="Hi @admin, see app/auth.py",
                ),
            ]
        ),
        search_code=fake_search,
        get_issue_history=fake_history,
        post_comment_and_labels=fake_post,
    )

    final_state = await build_graph(deps).ainvoke(base_state())
    assert final_state["result"]["valid_files"] == ["app/auth.py"]
    assert posted == ["Hi @\u200badmin, see app/auth.py"]


async def test_llm_error_bubbles_up() -> None:
    """LLMError is not swallowed by the graph so the worker can post a fallback."""

    async def noop(*args: Any, **kwargs: Any) -> Any:
        return []

    deps = AgentDeps(
        llm=FakeLLM([LLMError("quota exceeded")]),
        search_code=noop,
        get_issue_history=noop,
        post_comment_and_labels=noop,
    )

    with pytest.raises(LLMError):
        await build_graph(deps).ainvoke(base_state())


def test_runs_endpoints_require_bearer_token(monkeypatch: pytest.MonkeyPatch) -> None:
    """GET /runs and /runs/{id} reject missing/wrong tokens and return JSON when authorized."""
    now = datetime(2026, 12, 1, tzinfo=UTC)
    fake_run = SimpleNamespace(
        id=1,
        delivery_id="d-1",
        repo="owner/repo",
        issue_number=7,
        status="succeeded",
        category="bug",
        confidence=0.9,
        model="gemini-3.8-flash",
        input_tokens=10,
        output_tokens=5,
        cost_usd=Decimal("0.000005"),
        latency_ms=120,
        error=None,
        created_at=now,
        finished_at=now,
    )
    fake_call = SimpleNamespace(
        id=1,
        tool="search_code",
        input={"repo": "owner/repo"},
        output={"count": 1},
        success=True,
        latency_ms=15,
        created_at=now,
    )

    class FakeSession:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

    async def fake_list_runs(session: Any, limit: int = 50) -> list[Any]:
        return [fake_run]

    async def fake_get_run(session: Any, run_id: int) -> Any:
        return fake_run if run_id == 1 else None

    async def fake_get_calls(session: Any, run_id: int) -> list[Any]:
        return [fake_call]

    monkeypatch.setattr(runs.repository, "list_runs", fake_list_runs)
    monkeypatch.setattr(runs.repository, "get_run", fake_get_run)
    monkeypatch.setattr(runs.repository, "get_run_tool_calls", fake_get_calls)

    app = FastAPI()
    app.include_router(runs.router)
    app.state.session_factory = FakeSession
    client = TestClient(app)

    # Empty token refuses all requests.
    monkeypatch.setenv("RUNS_API_TOKEN", "")
    get_settings.cache_clear()
    assert client.get("/runs", headers={"Authorization": "Bearer any"}).status_code == 401

    # Valid token works; missing or wrong token gets 401.
    monkeypatch.setenv("RUNS_API_TOKEN", "secret-runs-token")
    get_settings.cache_clear()
    assert client.get("/runs").status_code == 401
    assert client.get("/runs", headers={"Authorization": "Bearer wrong"}).status_code == 401

    resp = client.get("/runs", headers={"Authorization": "Bearer secret-runs-token"})
    assert resp.status_code == 200
    assert resp.json()[0]["cost_usd"] == "0.000005"

    detail = client.get("/runs/1", headers={"Authorization": "Bearer secret-runs-token"})
    assert detail.status_code == 200
    assert detail.json()["tool_calls"][0]["tool"] == "search_code"


async def test_current_issue_is_not_a_past_issue() -> None:
    """GitHub's search may return the issue being triaged; retrieve must drop it."""

    async def fake_search(repo: str, query: str) -> list[Any]:
        return []

    async def fake_history(repo: str, query: str, created_before: str | None = None) -> list[Any]:
        return [{"number": 3}, {"number": 7}]

    deps = SimpleNamespace(search_code=fake_search, get_issue_history=fake_history)

    result = await retrieve(base_state(), deps)

    assert result["past_issues"] == [{"number": 3}]
