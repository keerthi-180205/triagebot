"""Agent tool for searching indexed repository code chunks."""

from sqlalchemy.ext.asyncio import AsyncSession

from retrieval.embedder import Embedder
from retrieval.search import SearchResult, search_code


async def run_search_code(
    session: AsyncSession,
    embedder: Embedder,
    repo: str,
    query: str,
    k: int = 5,
) -> list[SearchResult]:
    """Search `repo` for the top-k code chunks matching `query`."""
    result = await search_code(session, embedder, repo, query, k=k)
    return result
