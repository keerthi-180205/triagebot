"""Accept a webhook delivery exactly once, without ever losing a job.

The trap: if the run row is saved but Redis is down, "duplicate, ignore" would drop the issue
forever. So the row starts as `received`, becomes `queued` only after the job is in Redis, and a
redelivery of a still-`received` row queues the job again.
"""

from typing import Any, Literal

from arq.connections import ArqRedis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from common.queue import enqueue_triage
from db import repository

Outcome = Literal["queued", "duplicate"]


async def accept_delivery(
    session_factory: async_sessionmaker[AsyncSession],
    redis: ArqRedis,
    delivery_id: str,
    run_values: dict[str, Any],
) -> Outcome:
    """Record the delivery and queue its job. Raise if queueing fails, so the route returns 503.

    run_values holds the columns for the new Run (repo, issue_number, installation_id, input...).
    """
    async with session_factory() as session:
        run_id = await repository.create_run_if_new(
            session, delivery_id=delivery_id, status="received", **run_values
        )
        # Commit before queueing: the row must survive a Redis failure, and it must exist
        # before a worker can pick up the job.
        await session.commit()

        if run_id is None:
            # Seen before. Only a run that never reached the queue needs more work.
            run = await repository.get_run_by_delivery_id(session, delivery_id)
            if run.status != "received":
                return "duplicate"
            run_id = run.id

        # If this raises, the row stays "received", so a redelivery queues it again.
        await enqueue_triage(redis, run_id, delivery_id)
        await repository.set_run_status(session, run_id, "queued", only_if="received")
        await session.commit()
        return "queued"
