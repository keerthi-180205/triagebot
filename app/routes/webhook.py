"""POST /webhook: receives GitHub events, verifies them and queues triage jobs."""

import logging

from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import ValidationError

from app.idempotency import accept_delivery
from app.schemas import IssueEvent
from app.security import verify_signature
from common.config import get_settings
from common.logging import log_context

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/webhook")
async def webhook(
    request: Request,
    x_hub_signature_256: str | None = Header(default=None),
    x_github_event: str | None = Header(default=None),
    x_github_delivery: str | None = Header(default=None),
) -> dict[str, str]:
    """Handle one GitHub delivery: check it, then record and queue it."""
    # Verify the raw bytes first. Nothing in the request is trusted before this passes.
    body = await request.body()
    secret = get_settings().github_webhook_secret.get_secret_value()
    if not verify_signature(secret, body, x_hub_signature_256):
        raise HTTPException(status_code=401)

    if not x_github_delivery or not x_github_event:
        raise HTTPException(status_code=400)

    # Checked before parsing: other events (such as "ping") have a different payload.
    if x_github_event != "issues":
        return {"status": "ignored"}

    try:
        event = IssueEvent.model_validate_json(body)
    except ValidationError:
        raise HTTPException(status_code=422)

    # Ignoring bots stops TriageBot from ever answering itself.
    if event.action != "opened" or event.sender.type == "Bot":
        return {"status": "ignored"}

    with log_context(delivery_id=x_github_delivery):
        try:
            outcome = await accept_delivery(
                request.app.state.session_factory,
                request.app.state.redis,
                x_github_delivery,
                {
                    "repo": event.repository.full_name,
                    "issue_number": event.issue.number,
                    "installation_id": event.installation.id,
                    "input": {
                        "title": event.issue.title,
                        "body": event.issue.body,
                        "created_at": event.issue.created_at,
                    },
                },
            )
        except Exception:
            logger.exception("Could not accept the delivery")
            # 503 tells the sender it failed, so the delivery can be sent again.
            raise HTTPException(status_code=503)

        logger.info("Delivery %s", outcome)

    return {"status": outcome}
