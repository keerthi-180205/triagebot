"""Redis connection and job queue (arq). The worker picks these jobs up in step 3."""

from arq import create_pool
from arq.connections import ArqRedis, RedisSettings


async def create_redis_pool(redis_url: str) -> ArqRedis:
    """Open the Redis connection pool used to queue jobs."""
    return await create_pool(RedisSettings.from_dsn(redis_url))


async def enqueue_triage(redis: ArqRedis, run_id: int, delivery_id: str) -> bool:
    """Queue the triage job for a run. Return True if queued, False if it was already queued.

    Using delivery_id as the job id means the same job can never be queued twice.
    """
    job = await redis.enqueue_job("triage_issue", run_id, _job_id=delivery_id)
    return job is not None
