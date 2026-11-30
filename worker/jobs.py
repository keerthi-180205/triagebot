"""The jobs the worker runs. Step 3 adds retries, GitHub calls and the fallback comment."""

import asyncio
import logging

import httpx
from arq import Retry

from common.config import get_settings
from common.github_client import GitHubClient, TransientError
from common.logging import log_context, setup_logging
from db import repository
from db.session import create_engine, create_session_factory
from worker.fallback import comment_marker, post_fallback

logger = logging.getLogger(__name__)

# The placeholder comment for step 3. The agent writes real comments in step 5.
COMMENT_TEXT = "Thanks for opening this issue. TriageBot has received it."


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


async def run_triage(ctx: dict, run_id: int) -> None:
    """Load the run, comment on its issue once, and record the result."""
    async with ctx["session_factory"]() as session:
        run = await repository.get_run(session, run_id)
        if run is None:
            logger.warning("Run not found")
            return

        await repository.set_run_status(session, run_id, "running")
        await session.commit()

        github = ctx["github"]
        marker = comment_marker(run_id)
        comments = await github.list_comments(run.installation_id, run.repo, run.issue_number)
        already_posted = any(marker in (c["body"] or "") for c in comments)

        if not already_posted:
            body = f"{COMMENT_TEXT}\n\n{marker}"
            await github.add_comment(run.installation_id, run.repo, run.issue_number, body)

        await repository.finish_run(session, run_id, "succeeded")
        await session.commit()


async def triage_issue(ctx: dict, run_id: int) -> None:
    """Handle one queued issue. The name must match the one used in common/queue.py.

    arq retries a job only when it raises Retry, so this function decides: retry a temporary
    problem while tries remain, otherwise post the fallback comment.
    """
    with log_context(run_id=run_id):
        logger.info(f"Received job, try {ctx['job_try']}")
        settings = get_settings()
        try:
            async with asyncio.timeout(settings.agent_timeout_s):
                await run_triage(ctx, run_id)
        except TransientError as exc:
            if ctx["job_try"] < settings.job_max_tries:
                raise Retry(defer=2 ** ctx["job_try"]) from exc
            await post_fallback(ctx, run_id, exc)
        except Exception as exc:
            logger.exception("Triage failed")
            await post_fallback(ctx, run_id, exc)
        
