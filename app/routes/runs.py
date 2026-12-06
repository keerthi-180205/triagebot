"""Read-only /runs and /runs/{id} endpoints, protected by a Bearer token."""

import secrets
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request

from common.config import get_settings
from db import repository

router = APIRouter()


def require_runs_token(authorization: str | None = Header(default=None)) -> None:
    """Verify `Authorization: Bearer <RUNS_API_TOKEN>` in constant time."""
    token = get_settings().runs_api_token.get_secret_value()
    if not token or not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401)
    provided = authorization.removeprefix("Bearer ")
    if not secrets.compare_digest(provided, token):
        raise HTTPException(status_code=401)


def _serialize_run(run: Any) -> dict[str, Any]:
    """Convert a Run ORM object into a JSON-serializable dict."""
    return {
        "id": run.id,
        "delivery_id": run.delivery_id,
        "repo": run.repo,
        "issue_number": run.issue_number,
        "status": run.status,
        "category": run.category,
        "confidence": run.confidence,
        "model": run.model,
        "input_tokens": run.input_tokens,
        "output_tokens": run.output_tokens,
        "cost_usd": str(run.cost_usd) if run.cost_usd is not None else None,
        "latency_ms": run.latency_ms,
        "error": run.error,
        "created_at": run.created_at.isoformat() if run.created_at else None,
        "finished_at": run.finished_at.isoformat() if run.finished_at else None,
    }


def _serialize_tool_call(call: Any) -> dict[str, Any]:
    """Convert a ToolCall ORM object into a JSON-serializable dict."""
    return {
        "id": call.id,
        "tool": call.tool,
        "input": call.input,
        "output": call.output,
        "success": call.success,
        "latency_ms": call.latency_ms,
        "created_at": call.created_at.isoformat() if call.created_at else None,
    }


@router.get("/runs", dependencies=[Depends(require_runs_token)])
async def list_runs(request: Request, limit: int = 50) -> list[dict[str, Any]]:
    """Return the most recent triage runs."""
    async with request.app.state.session_factory() as session:
        runs = await repository.list_runs(session, limit=limit)
        return [_serialize_run(r) for r in runs]


@router.get("/runs/{run_id}", dependencies=[Depends(require_runs_token)])
async def get_run_detail(request: Request, run_id: int) -> dict[str, Any]:
    """Return one run with its tool calls, or 404 if not found."""
    async with request.app.state.session_factory() as session:
        run = await repository.get_run(session, run_id)
        if run is None:
            raise HTTPException(status_code=404)
        calls = await repository.get_run_tool_calls(session, run_id)
        return {
            **_serialize_run(run),
            "tool_calls": [_serialize_tool_call(c) for c in calls],
        }
