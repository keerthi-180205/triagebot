"""CLI script to index a GitHub repository: `python -m scripts.index_repo owner/name`."""

import argparse
import asyncio

from common.config import get_settings
from db.session import create_engine, create_session_factory
from retrieval.embedder import Embedder
from retrieval.indexer import index_repo


async def run(repo: str, commit_sha: str | None = None) -> int:
    """Create DB engine + embedder, index `repo`, and dispose the engine cleanly."""
    settings = get_settings()
    embedder = Embedder(settings)
    engine = create_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    try:
        async with session_factory() as session:
            return await index_repo(session, embedder, repo, commit_sha)
    finally:
        await engine.dispose()


def main() -> None:
    """Parse CLI arguments (`repo` and optional `--sha`) and run the indexer."""
    parser = argparse.ArgumentParser(description="Index a GitHub repository into pgvector.")
    parser.add_argument("repo", help="Repository in owner/name format")
    parser.add_argument("--sha", default=None, help="Optional commit SHA to index")
    args = parser.parse_args()
    count = asyncio.run(run(args.repo, args.sha))
    print(f"Indexed {count} chunks for {args.repo}")


if __name__ == "__main__":
    main()
