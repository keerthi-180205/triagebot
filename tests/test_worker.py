"""Tests for the worker: one comment per run, retries, and the fallback comment.

No test here touches real Postgres or GitHub. The worker gets a fake database and a fake GitHub.
"""

import asyncio
from types import SimpleNamespace
from typing import Any, Self

import pytest
from arq import Retry

from agent.llm import TokenUsage
from agent.schemas import Category, Classification, Decision
from common.github_client import GitHubError, TransientError
from db import repository
from worker.fallback import FALLBACK_TEXT
from worker.jobs import triage_issue


class FakeSession:
    """Stand-in for a database session. A tool call is kept only if it is committed."""

    def __init__(self, saved: list[dict[str, Any]] | None = None) -> None:
        self.saved = [] if saved is None else saved
        self.pending: list[dict[str, Any]] = []

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *args: object) -> None:
        return None

    async def commit(self) -> None:
        self.saved.extend(self.pending)
        self.pending.clear()

    async def rollback(self) -> None:
        self.pending.clear()

    async def execute(self, stmt: Any) -> SimpleNamespace:
        return SimpleNamespace(all=list)


class FakeLLM:
    """Stand-in for LLMClient returning fixed classification and decision."""

    async def structured(
        self, *, system: str, user: str, schema: type[Any]
    ) -> tuple[Any, TokenUsage, str]:
        if schema is Classification:
            return (
                Classification(category=Category.BUG, confidence=0.9, reason="Crash"),
                TokenUsage(10, 5),
                "fake-model",
            )
        return (
            Decision(action="ask_for_info", files=[], comment="Please share logs."),
            TokenUsage(10, 5),
            "fake-model",
        )


class FakeEmbedder:
    """Stand-in for Embedder."""

    async def embed_query(self, text: str) -> list[float]:
        return [0.1] * 768


class FakeGitHub:
    """Stand-in for the GitHub client.

    comments  the comments on the issue
    errors    errors to raise, one for each call, before calls start working again
    """

    def __init__(self) -> None:
        self.comments: list[dict[str, str]] = []
        self.labels: list[list[str]] = []
        self.errors: list[Exception] = []

    async def search_issues(
        self, installation_id: int, query: str, limit: int = 5
    ) -> list[dict[str, Any]]:
        if self.errors:
            raise self.errors.pop(0)
        return []

    async def add_labels(
        self, installation_id: int, repo: str, issue_number: int, labels: list[str]
    ) -> None:
        if self.errors:
            raise self.errors.pop(0)
        self.labels.append(labels)

    async def list_comments(self, installation_id: int, repo: str, issue_number: int) -> list:
        if self.errors:
            raise self.errors.pop(0)
        return list(self.comments)

    async def add_comment(
        self, installation_id: int, repo: str, issue_number: int, body: str
    ) -> None:
        if self.errors:
            raise self.errors.pop(0)
        self.comments.append({"body": body})


@pytest.fixture
def run(monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """One saved run with id 5. The real database queries are replaced to use it."""
    saved = SimpleNamespace(
        id=5,
        repo="owner/repo",
        issue_number=7,
        installation_id=99,
        status="queued",
        error=None,
        input={"title": "App crashes", "body": "Traceback..."},
        tool_calls=[],  # tool calls that were committed
    )

    async def get_run(session: Any, run_id: int) -> Any:
        return saved if run_id == saved.id else None

    async def set_run_status(
        session: Any, run_id: int, status: str, only_if: str | None = None
    ) -> None:
        saved.status = status

    async def finish_run(
        session: Any, run_id: int, status: str, error: str | None = None, **kwargs: Any
    ) -> None:
        saved.status = status
        saved.error = error

    async def add_tool_call(session: FakeSession, **kwargs: Any) -> None:
        session.pending.append(kwargs)

    monkeypatch.setattr(repository, "get_run", get_run)
    monkeypatch.setattr(repository, "set_run_status", set_run_status)
    monkeypatch.setattr(repository, "finish_run", finish_run)
    monkeypatch.setattr(repository, "add_tool_call", add_tool_call)
    monkeypatch.setenv("JOB_MAX_TRIES", "3")
    return saved


@pytest.fixture
def github() -> FakeGitHub:
    return FakeGitHub()


@pytest.fixture
def ctx(run: SimpleNamespace, github: FakeGitHub) -> dict:
    """What arq passes to a job. Change ctx["job_try"] to act like a later attempt."""
    return {
        "session_factory": lambda: FakeSession(run.tool_calls),
        "github": github,
        "llm": FakeLLM(),
        "embedder": FakeEmbedder(),
        "job_try": 1,
    }


async def test_new_run_posts_one_comment(run, github, ctx) -> None:
    """Worked example."""
    await triage_issue(ctx, 5)

    assert len(github.comments) == 1
    assert "triagebot:run=5" in github.comments[0]["body"]
    assert run.status == "succeeded"


async def test_same_run_twice_posts_only_once(run, github, ctx) -> None:
    await triage_issue(ctx, 5)
    await triage_issue(ctx, 5)

    assert len(github.comments) == 1
    assert run.status == "succeeded"


async def test_temporary_error_is_retried(run, github, ctx) -> None:
    github.errors = [TransientError("503")]

    with pytest.raises(Retry):
        await triage_issue(ctx, 5)

    assert github.comments == []
    assert run.status == "running"


async def test_temporary_error_on_last_try_posts_fallback(run, github, ctx) -> None:
    ctx["job_try"] = 3
    github.errors = [TransientError("503")]

    await triage_issue(ctx, 5)

    assert run.status == "fallback"
    assert len(github.comments) == 1
    assert FALLBACK_TEXT in github.comments[0]["body"]


async def test_permanent_error_posts_fallback(run, github, ctx) -> None:
    github.errors = [GitHubError("404")]

    await triage_issue(ctx, 5)

    assert run.status == "fallback"
    assert len(github.comments) == 1
    assert "404" in run.error


async def test_run_is_failed_when_fallback_also_fails(run, github, ctx) -> None:
    # The first error breaks the normal comment, the second breaks the fallback comment.
    github.errors = [GitHubError("404"), GitHubError("404")]

    await triage_issue(ctx, 5)

    assert run.status == "failed"
    assert github.comments == []


async def test_failed_tool_call_is_saved(run, github, ctx) -> None:
    """A failing run keeps its records, so the tool success rate can be measured."""
    github.errors = [GitHubError("404")]

    await triage_issue(ctx, 5)

    assert [(c["tool"], c["success"]) for c in run.tool_calls] == [
        ("search_code", True),
        ("get_issue_history", False),
    ]
    assert "404" in run.tool_calls[-1]["output_data"]["error"]


async def test_timed_out_tool_call_is_saved(
    run, github, ctx, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The time limit stops a tool with CancelledError, which must be recorded too."""

    async def hang(*args: Any, **kwargs: Any) -> None:
        await asyncio.sleep(30)

    monkeypatch.setattr(github, "search_issues", hang)
    monkeypatch.setenv("AGENT_TIMEOUT_S", "1")

    await triage_issue(ctx, 5)

    assert run.status == "fallback"
    assert run.tool_calls[-1]["tool"] == "get_issue_history"
    assert run.tool_calls[-1]["success"] is False
