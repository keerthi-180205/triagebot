"""Search indexed repository chunks by vector similarity."""

from dataclasses import dataclass

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Chunk
from retrieval.embedder import Embedder


@dataclass(frozen=True)
class SearchResult:
    """One matching code chunk and its cosine distance (smaller = closer match)."""

    path: str
    start_line: int
    end_line: int
    content: str
    distance: float


# Left out of results: these files describe the code instead of being the code, and they ranked
# above the source files in test searches.
EXCLUDED_PATHS = ("tests/%", "docs/%", "%.md")


def search_statement(
    repo: str, query_vector: list[float], k: int = 5
) -> Select[tuple[Chunk, float]]:
    """Build the SQLAlchemy query for the top-k closest code chunks in `repo`.

    Tests and documents (EXCLUDED_PATHS) are never returned.
    """
    distance = Chunk.embedding.cosine_distance(query_vector)
    statement = (
        select(Chunk, distance.label("distance"))
        .where(Chunk.repo == repo)
        .order_by(distance)
        .limit(k)
    )
    for pattern in EXCLUDED_PATHS:
        # ILIKE ignores case, so README.MD is skipped too. PostgreSQL's LIKE does not.
        statement = statement.where(Chunk.path.not_ilike(pattern))
    return statement


async def search_code(
    session: AsyncSession,
    embedder: Embedder,
    repo: str,
    query: str,
    k: int = 5,
) -> list[SearchResult]:
    """Embed `query` and return the top-k most relevant code chunks for `repo`."""

    if not query.strip():
        return []

    query_vector = await embedder.embed_query(query)
    rows = await session.execute(search_statement(repo, query_vector, k))
    return [
        SearchResult(
            path=chunk.path,
            start_line=chunk.start_line,
            end_line=chunk.end_line,
            content=chunk.content,
            distance=float(distance),
        )
        for chunk, distance in rows.all()
    ]
