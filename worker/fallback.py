"""What to do when a run cannot be completed: tell the issue's author and record why."""

import logging

from db import repository

logger = logging.getLogger(__name__)

FALLBACK_TEXT = "TriageBot could not process this issue automatically."


def comment_marker(run_id: int) -> str:
    """Hidden mark that shows a comment belongs to this run. GitHub does not display it."""
    return f"<!-- triagebot:run={run_id} -->"


async def post_fallback(ctx: dict, run_id: int, error: Exception) -> None:
    """Post the fallback comment once and mark the run "fallback", or "failed" if that fails."""
    async with ctx["session_factory"]() as session:
        run = await repository.get_run(session, run_id)
        if run is None:
            return

        try:
            github = ctx["github"]
            marker = comment_marker(run_id)
            comments = await github.list_comments(run.installation_id, run.repo, run.issue_number)
            if not any(marker in (c["body"] or "") for c in comments):
                body = f"{FALLBACK_TEXT}\n\n{marker}"
                await github.add_comment(run.installation_id, run.repo, run.issue_number, body)
            status = "fallback"
        except Exception:
            logger.exception("Could not post the fallback comment")
            status = "failed"

        # repr keeps the error's type: a TimeoutError has no message, so str() would be empty.
        await repository.finish_run(session, run_id, status, error=repr(error))
        await session.commit()
