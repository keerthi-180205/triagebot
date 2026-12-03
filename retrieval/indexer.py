"""Index a repository's code chunks and embeddings into PostgreSQL."""

import hashlib

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import Chunk
from retrieval.chunker import chunk_repo
from retrieval.cloner import cloned_repo
from retrieval.embedder import Embedder


def content_hash(text: str) -> str:
    """Return a SHA-256 hex digest of chunk text (lets us skip unchanged chunks later)."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


async def index_repo(
    session: AsyncSession,
    embedder: Embedder,
    repo: str,
    commit_sha: str | None = None,
) -> int:
    """Clone, chunk, embed, and replace all chunks for `repo` in one transaction.

    Returns the number of chunks stored.
    """
    with cloned_repo(repo, commit_sha) as (folder, sha):
        chunks = chunk_repo(folder)

    vectors = await embedder.embed_documents(chunks)

    async with session.begin():
        await session.execute(delete(Chunk).where(Chunk.repo == repo))
        rows = [
            Chunk(
                repo=repo,
                commit_sha=sha,
                path=chunk.path,
                start_line=chunk.start_line,
                end_line=chunk.end_line,
                content=chunk.content,
                embedding=vector,
                content_hash=content_hash(chunk.content),
            )
            for chunk, vector in zip(chunks, vectors, strict=True)
        ]
        session.add_all(rows)
        return len(rows)
