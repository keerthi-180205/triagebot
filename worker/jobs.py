"""The jobs the worker runs: executes the triage agent and logs runs and tool calls."""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any

import httpx
from arq import Retry

from agent.graph import AgentDeps, build_graph
from agent.llm import LLMClient, calculate_cost
from agent.state import TriageState
from agent.tools.get_issue_history import get_issue_history
from agent.tools.post_comment_and_labels import post_comment_and_labels
from agent.tools.search_code import run_search_code
from common.config import get_settings
from common.github_client import GitHubClient, TransientError
from common.logging import log_context, setup_logging
from db import repository
from db.session import create_engine, create_session_factory
from retrieval.embedder import Embedder
from worker.fallback import post_fallback

logger = logging.getLogger(__name__)


async def startup(ctx: dict) -> None:
    """Runs once when the worker starts: set up logging, DB, HTTP, GitHub, LLM, and embedder."""
    setup_logging()
    settings = get_settings()
    ctx["engine"] = create_engine(settings.database_url)
    ctx["session_factory"] = create_session_factory(ctx["engine"])
    ctx["http"] = httpx.AsyncClient(timeout=10)
    ctx["github"] = GitHubClient(settings=settings, http=ctx["http"])
    ctx["llm"] = LLMClient(settings)
    ctx["embedder"] = Embedder(settings)


async def shutdown(ctx: dict) -> None:
    """Runs once when the worker stops: close the HTTP client and the database engine."""
    await ctx["http"].aclose()
    await ctx["engine"].dispose()


async def _timed_tool(
    session: Any,
    run_id: int,
    tool: str,
    input_data: dict[str, Any],
    call: Callable[[], Awaitable[Any]],
    summarize: Callable[[Any], dict[str, Any]],
) -> Any:
    """Run one tool call, time it, and record its outcome in `tool_calls`.

    Each record is committed at once, so it is kept even if the run fails later.
    """
    started = time.monotonic()

    async def record(output_data: dict[str, Any], success: bool) -> None:
        await repository.add_tool_call(
            session,
            run_id=run_id,
            tool=tool,
            input_data=input_data,
            output_data=output_data,
            success=success,
            latency_ms=int((time.monotonic() - started) * 1000),
        )
        await session.commit()

    try:
        result = await call()
    # CancelledError is how the run's time limit stops a tool. It is not an Exception.
    except (Exception, asyncio.CancelledError) as exc:
        try:
            # After a failed query, Postgres accepts nothing more until a rollback.
            await session.rollback()
            await record({"error": repr(exc)}, success=False)
        except Exception:
            # Never replace the original error: the retry decision depends on its type.
            logger.exception("Could not record the failed tool call")
        raise

    await record(summarize(result), success=True)
    return result


def make_deps(ctx: dict, session: Any, run_id: int) -> AgentDeps:
    """Build AgentDeps with tool wrappers that log every call to PostgreSQL."""
    github = ctx["github"]
    embedder = ctx["embedder"]

    async def search_code_tool(repo: str, query: str, k: int = 5) -> Any:
        return await _timed_tool(
            session,
            run_id,
            "search_code",
            {"repo": repo, "query": query[:200], "k": k},
            lambda: run_search_code(session, embedder, repo, query, k=k),
            lambda res: {"count": len(res), "paths": [r.path for r in res]},
        )

    async def issue_history_tool(
        repo: str, query: str, *, created_before: str | None = None, limit: int = 5
    ) -> Any:
        return await _timed_tool(
            session,
            run_id,
            "get_issue_history",
            {"repo": repo, "query": query[:200], "created_before": created_before, "limit": limit},
            lambda: get_issue_history(
                github,
                ctx["installation_id"],
                repo,
                query,
                created_before=created_before,
                limit=limit,
            ),
            lambda res: {"count": len(res), "numbers": [i.get("number") for i in res]},
        )

    async def post_tool(
        installation_id: int,
        repo: str,
        issue_number: int,
        target_run_id: int,
        labels: list[str],
        comment: str,
    ) -> dict[str, Any]:
        return await _timed_tool(
            session,
            run_id,
            "post_comment_and_labels",
            {"repo": repo, "issue_number": issue_number, "labels": labels},
            lambda: post_comment_and_labels(
                github, installation_id, repo, issue_number, target_run_id, labels, comment
            ),
            lambda res: res,
        )

    return AgentDeps(
        llm=ctx["llm"],
        search_code=search_code_tool,
        get_issue_history=issue_history_tool,
        post_comment_and_labels=post_tool,
    )


async def run_triage(ctx: dict, run_id: int) -> None:
    """Load the run, invoke the triage agent graph, and save metrics and tool calls."""
    settings = get_settings()
    started = time.monotonic()
    async with ctx["session_factory"]() as session:
        run = await repository.get_run(session, run_id)
        if run is None:
            logger.warning("Run not found")
            return

        await repository.set_run_status(session, run_id, "running")
        await session.commit()

        payload = run.input or {}
        state: TriageState = {
            "run_id": run_id,
            "repo": run.repo,
            "issue_number": run.issue_number,
            "installation_id": run.installation_id,
            "title": payload.get("title") or "",
            "body": payload.get("body") or "",
            "created_at": payload.get("created_at") or "",
        }
        deps = make_deps(
            {**ctx, "installation_id": run.installation_id},
            session,
            run_id,
        )
        final_state = await build_graph(deps).ainvoke(
            state,
            config={"recursion_limit": settings.agent_max_steps},
        )

        latency_ms = int((time.monotonic() - started) * 1000)
        classification = final_state["classification"]
        cost_usd = calculate_cost(deps.model or "", deps.input_tokens, deps.output_tokens)
        await repository.finish_run(
            session,
            run_id,
            "succeeded",
            category=classification.category.value,
            confidence=classification.confidence,
            model=deps.model,
            input_tokens=deps.input_tokens,
            output_tokens=deps.output_tokens,
            cost_usd=cost_usd,
            latency_ms=latency_ms,
        )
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
