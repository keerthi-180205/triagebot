"""Tests for the worker: one comment per run, retries, and the fallback comment.

No test here touches real Postgres or GitHub. The worker gets a fake database and a fake GitHub.
"""

from types import SimpleNamespace
from typing import Any, Self

import pytest
from arq import Retry

from common.github_client import GitHubError, TransientError
from db import repository
from worker.fallback import FALLBACK_TEXT
from worker.jobs import triage_issue


class FakeSession:
    """Stand-in for a database session."""

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *args: object) -> None:
        return None

    async def commit(self) -> None:
        return None


class FakeGitHub:
    """Stand-in for the GitHub client.

    comments  the comments on the issue
    errors    errors to raise, one for each call, before calls start working again
    """

    def __init__(self) -> None:
        self.comments: list[dict[str, str]] = []
        self.errors: list[Exception] = []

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
        id=5, repo="owner/repo", issue_number=7, installation_id=99, status="queued", error=None
    )

    async def get_run(session: Any, run_id: int) -> Any:
        return saved if run_id == saved.id else None

    async def set_run_status(
        session: Any, run_id: int, status: str, only_if: str | None = None
    ) -> None:
        saved.status = status

    async def finish_run(session: Any, run_id: int, status: str, error: str | None = None) -> None:
        saved.status = status
        saved.error = error

    monkeypatch.setattr(repository, "get_run", get_run)
    monkeypatch.setattr(repository, "set_run_status", set_run_status)
    monkeypatch.setattr(repository, "finish_run", finish_run)
    monkeypatch.setenv("JOB_MAX_TRIES", "3")
    return saved


@pytest.fixture
def github() -> FakeGitHub:
    return FakeGitHub()


@pytest.fixture
def ctx(github: FakeGitHub) -> dict:
    """What arq passes to a job. Change ctx["job_try"] to act like a later attempt."""
    return {"session_factory": FakeSession, "github": github, "job_try": 1}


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
