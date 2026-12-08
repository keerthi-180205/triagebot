"""Tests for POST /webhook: each kind of request gets the right status code and answer.

The `send` fixture (see conftest.py) posts a signed request. `store` shows what was saved.
These tests are normal functions: no async and no await.
"""


def test_new_issue_is_queued(send, store) -> None:
    """Worked example."""
    response = send()

    assert response.status_code == 200
    assert response.json() == {"status": "queued"}
    assert store.jobs == ["delivery-1"]


def test_bad_signature_gets_401(send, store) -> None:
    response = send(signature="sha256=bad")

    assert response.status_code == 401
    assert store.runs == {}


def test_missing_delivery_id_gets_400(send) -> None:
    response = send(delivery=None)
    assert response.status_code == 400


def test_other_event_is_ignored(send, store) -> None:
    response = send(event="ping")

    assert response.status_code == 200
    assert response.json() == {"status": "ignored"}
    assert len(store.runs) == 0


def test_invalid_payload_gets_422(send) -> None:
    response = send({"action": "opened"})

    assert response.status_code == 422


def test_bot_sender_is_ignored(send, store, issue_payload) -> None:
    issue_payload["sender"]["type"] = "Bot"
    response = send()
    assert response.status_code == 200
    assert response.json() == {"status": "ignored"}
    assert len(store.runs) == 0


def test_same_delivery_twice_creates_one_job(send, store) -> None:
    send()
    response = send()

    assert response.status_code == 200
    assert response.json() == {"status": "duplicate"}
    assert len(store.runs) == 1
    assert store.jobs == ["delivery-1"]


def test_redis_failure_gets_503_then_redelivery_works(send, store) -> None:
    store.redis_down = True
    response = send()

    assert response.status_code == 503
    assert store.jobs == []

    store.redis_down = False
    response = send()

    assert response.status_code == 200
    assert response.json() == {"status": "queued"}
    assert store.jobs == ["delivery-1"]


def test_issue_date_is_saved(send, store, issue_payload) -> None:
    """The worker needs the date to search only for older issues."""
    issue_payload["issue"]["created_at"] = "2026-12-01T10:00:00Z"
    send()

    assert store.runs["delivery-1"].input["created_at"] == "2026-12-01T10:00:00Z"
