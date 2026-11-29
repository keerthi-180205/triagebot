"""The jobs the worker runs. Step 3 adds retries, GitHub calls and the fallback comment."""

import logging

import httpx

from common.config import get_settings
from common.github_client import GitHubClient
from common.logging import log_context, setup_logging
from db.session import create_engine, create_session_factory

logger = logging.getLogger(__name__)


async def startup(ctx: dict) -> None:
    """Runs once when the worker starts: set up logging and the database.

    ctx is a dictionary arq passes to every job. Put shared things in it.
    """
    setup_logging()
    ctx["engine"] = create_engine(get_settings().database_url)
    ctx["session_factory"] = create_session_factory(ctx["engine"])
    ctx["http"] = httpx.AsyncClient(timeout=10)
    ctx["github"] = GitHubClient(settings=get_settings(), http=ctx["http"])


async def shutdown(ctx: dict) -> None:
    """Runs once when the worker stops: close the HTTP client and the database engine."""
    await ctx["http"].aclose()
    await ctx["engine"].dispose()


async def triage_issue(ctx: dict, run_id: int) -> None:
    """Handle one queued issue. The name must match the one used in common/queue.py.

    For now it only logs that the job arrived, to prove the queue works end to end.
    """
    with log_context(run_id=run_id):
        logger.info(f"Received job, try {ctx['job_try']}")
