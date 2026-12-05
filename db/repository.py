"""Database queries. Routes and the worker call these instead of writing SQL themselves."""

from decimal import Decimal
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Run, ToolCall


async def create_run_if_new(session: AsyncSession, **values: Any) -> int | None:
    """Insert a run and return its id, or return None if the delivery_id already exists.

    The unique constraint on delivery_id decides, so two requests arriving at the same moment
    cannot both insert. This does not commit; the caller does.
    """
    stmt = (
        insert(Run)
        .values(**values)
        .on_conflict_do_nothing(index_elements=["delivery_id"])
        .returning(Run.id)
    )
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def get_run_by_delivery_id(session: AsyncSession, delivery_id: str) -> Run | None:
    """Return the run for this delivery, or None."""
    stmt = select(Run).where(Run.delivery_id == delivery_id)
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def set_run_status(
    session: AsyncSession, run_id: int, status: str, only_if: str | None = None
) -> None:
    """Set the status of one run. With only_if, change it only from that status. No commit."""
    stmt = update(Run).where(Run.id == run_id).values(status=status)
    if only_if is not None:
        stmt = stmt.where(Run.status == only_if)
    await session.execute(stmt)


async def get_run(session: AsyncSession, run_id: int) -> Run | None:
    """Return the run with this id, or None. The worker uses it to load a job's details."""
    stmt = select(Run).where(Run.id == run_id)
    result = await session.execute(stmt)
    return result.scalar_one_or_none()


async def finish_run(
    session: AsyncSession,
    run_id: int,
    status: str,
    error: str | None = None,
    *,
    category: str | None = None,
    confidence: float | None = None,
    model: str | None = None,
    input_tokens: int | None = None,
    output_tokens: int | None = None,
    cost_usd: Decimal | None = None,
    latency_ms: int | None = None,
) -> None:
    """Record how a run ended: status, error, metrics, and finish time. Does not commit."""
    stmt = (
        update(Run)
        .where(Run.id == run_id)
        .values(
            status=status,
            error=error,
            category=category,
            confidence=confidence,
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_usd=cost_usd,
            latency_ms=latency_ms,
            finished_at=func.now(),
        )
    )
    await session.execute(stmt)


async def add_tool_call(
    session: AsyncSession,
    *,
    run_id: int,
    tool: str,
    input_data: dict[str, Any],
    output_data: dict[str, Any] | None,
    success: bool,
    latency_ms: int,
) -> None:
    """Insert one row into tool_calls (including failed calls). Does not commit."""
    tool_call = ToolCall(
        run_id=run_id,
        tool=tool,
        input=input_data,
        output=output_data,
        success=success,
        latency_ms=latency_ms,
    )
    session.add(tool_call)


async def list_runs(session: AsyncSession, limit: int = 50) -> list[Run]:
    """Return the most recent `limit` runs, newest first."""
    stmt = select(Run).order_by(Run.id.desc()).limit(limit)
    result = await session.execute(stmt)
    return list(result.scalars().all())


async def get_run_tool_calls(session: AsyncSession, run_id: int) -> list[ToolCall]:
    """Return all tool calls for `run_id`, in chronological order."""
    stmt = select(ToolCall).where(ToolCall.run_id == run_id).order_by(ToolCall.id)
    result = await session.execute(stmt)
    return list(result.scalars().all())
