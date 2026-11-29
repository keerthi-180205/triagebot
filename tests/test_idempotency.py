"""Tests for accept_delivery: one delivery makes one run and one job, and nothing gets lost."""

import pytest

from app.idempotency import accept_delivery

VALUES = {"repo": "owner/repo", "issue_number": 7, "installation_id": 99, "input": {}}


async def test_new_delivery_is_saved_and_queued(store, session_factory) -> None:
    """Worked example: arrange, act, then assert."""
    outcome = await accept_delivery(session_factory, None, "abc", VALUES)

    assert outcome == "queued"
    assert store.runs["abc"].status == "queued"
    assert store.jobs == ["abc"]


async def test_duplicate_delivery_is_ignored(store, session_factory) -> None:
    """The same delivery twice: the second one does nothing."""
    await accept_delivery(session_factory, None, "abc", VALUES)
    outcome = await accept_delivery(session_factory, None, "abc", VALUES)

    assert outcome == "duplicate"
    assert store.runs["abc"].status == "queued"
    assert store.jobs == ["abc"]
    assert len(store.runs) == 1


async def test_redis_failure_keeps_run_received(store, session_factory) -> None:
    """Redis is down: an error is raised, the run stays "received", nothing is queued."""
    store.redis_down = True

    with pytest.raises(ConnectionError):
        await accept_delivery(session_factory, None, "abc", VALUES)

    assert store.runs["abc"].status == "received"
    assert store.jobs == []


async def test_redelivery_after_failure_queues_the_job(store, session_factory) -> None:
    """After a failure, sending the delivery again finishes the job."""
    store.redis_down = True
    with pytest.raises(ConnectionError):
        await accept_delivery(session_factory, None, "abc", VALUES)

    store.redis_down = False
    outcome = await accept_delivery(session_factory, None, "abc", VALUES)

    assert outcome == "queued"
    assert store.runs["abc"].status == "queued"
    assert store.jobs == ["abc"]


async def test_run_is_committed_before_enqueue(store, session_factory) -> None:
    """The run must be saved before the job is queued."""
    await accept_delivery(session_factory, None, "abc", VALUES)

    assert store.events.index("commit") < store.events.index("enqueue")
