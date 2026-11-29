"""Shared test setup: fake settings, a fake database and queue, and a test web client.

pytest finds this file by its name. A test gets a fixture just by naming it as an argument.
No test here touches real Postgres, Redis or GitHub.
"""

import hashlib
import hmac
import json
from collections.abc import Callable, Iterator
from types import SimpleNamespace
from typing import Any, Self

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import idempotency
from app.routes import webhook
from common.config import get_settings

SECRET = "test-webhook-secret"


class FakeStore:
    """In-memory stand-in for the runs table and the job queue.

    runs    saved runs, by delivery_id (each has .id and .status)
    jobs    delivery ids that were queued
    events  the order of "commit" and "enqueue" calls
    Set redis_down = True to make queueing fail.
    """

    def __init__(self) -> None:
        self.runs: dict[str, SimpleNamespace] = {}
        self.jobs: list[str] = []
        self.events: list[str] = []
        self.redis_down = False

    async def create_run_if_new(self, session: Any, **values: Any) -> int | None:
        delivery_id = values["delivery_id"]
        if delivery_id in self.runs:
            return None
        self.runs[delivery_id] = SimpleNamespace(id=len(self.runs) + 1, **values)
        return self.runs[delivery_id].id

    async def get_run_by_delivery_id(self, session: Any, delivery_id: str) -> Any:
        return self.runs.get(delivery_id)

    async def set_run_status(
        self, session: Any, run_id: int, status: str, only_if: str | None = None
    ) -> None:
        for run in self.runs.values():
            if run.id == run_id and (only_if is None or run.status == only_if):
                run.status = status

    async def enqueue_triage(self, redis: Any, run_id: int, delivery_id: str) -> bool:
        if self.redis_down:
            raise ConnectionError("redis is down")
        self.events.append("enqueue")
        if delivery_id in self.jobs:
            return False
        self.jobs.append(delivery_id)
        return True


class FakeSession:
    """Stand-in for a database session. It only records commits."""

    def __init__(self, store: FakeStore) -> None:
        self.store = store

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *args: object) -> None:
        return None

    async def commit(self) -> None:
        self.store.events.append("commit")


@pytest.fixture(autouse=True)
def test_settings(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Use made-up settings for every test, instead of the ones in .env."""
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://unused:unused@localhost/unused")
    monkeypatch.setenv("GITHUB_WEBHOOK_SECRET", SECRET)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def store(monkeypatch: pytest.MonkeyPatch) -> FakeStore:
    """Replace the real database queries and queue with a FakeStore."""
    fake = FakeStore()
    for name in ("create_run_if_new", "get_run_by_delivery_id", "set_run_status"):
        monkeypatch.setattr(idempotency.repository, name, getattr(fake, name))
    monkeypatch.setattr(idempotency, "enqueue_triage", fake.enqueue_triage)
    return fake


@pytest.fixture
def session_factory(store: FakeStore) -> Callable[[], FakeSession]:
    return lambda: FakeSession(store)


@pytest.fixture
def issue_payload() -> dict[str, Any]:
    """A minimal `issues` / `opened` payload. Change it in a test to try other cases."""
    return {
        "action": "opened",
        "issue": {"number": 7, "title": "App crashes", "body": None},
        "repository": {"full_name": "owner/repo"},
        "installation": {"id": 99},
        "sender": {"type": "User"},
    }


@pytest.fixture
def send(
    session_factory: Callable[[], FakeSession], issue_payload: dict[str, Any]
) -> Callable[..., Any]:
    """Return a function that posts a webhook request and gives back the response.

    send()                        a valid new issue
    send(payload)                 your own payload
    send(event="ping")            another event type
    send(delivery="abc")          another delivery id; None leaves the header out
    send(signature="sha256=bad")  your own signature; None leaves the header out
    """
    app = FastAPI()
    app.include_router(webhook.router)
    app.state.session_factory = session_factory
    app.state.redis = object()
    client = TestClient(app)

    def _send(
        payload: dict[str, Any] | None = None,
        *,
        event: str | None = "issues",
        delivery: str | None = "delivery-1",
        signature: str | None = "valid",
    ) -> Any:
        body = json.dumps(issue_payload if payload is None else payload).encode()
        if signature == "valid":
            signature = "sha256=" + hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()
        headers = {
            "X-Hub-Signature-256": signature,
            "X-GitHub-Event": event,
            "X-GitHub-Delivery": delivery,
        }
        headers = {name: value for name, value in headers.items() if value is not None}
        return client.post("/webhook", content=body, headers=headers)

    return _send
