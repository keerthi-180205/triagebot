"""Tests for the retrieval pipeline: chunker, cloner, embedder, indexer and search.

No test here touches the network, git, Postgres, or the real Gemini API.
"""

from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Self

import pytest
from sqlalchemy.dialects import postgresql

from common.config import get_settings
from db.models import Chunk
from retrieval import cloner, indexer
from retrieval.chunker import MAX_FILE_BYTES, CodeChunk, chunk_repo, split_text
from retrieval.cloner import CloneError, cloned_repo
from retrieval.embedder import BATCH_SIZE, EMBEDDING_DIM, Embedder, EmbedderError
from retrieval.indexer import index_repo
from retrieval.search import EXCLUDED_PATHS, search_code, search_statement


class FakeAsyncModels:
    """Stand-in for client.aio.models that returns deterministic vectors."""

    def __init__(self, dim: int = EMBEDDING_DIM, drop_one: bool = False) -> None:
        self.calls: list[dict[str, Any]] = []
        self.dim = dim
        self.drop_one = drop_one

    async def embed_content(self, *, model: str, contents: Any, config: Any) -> SimpleNamespace:
        self.calls.append({"model": model, "contents": contents, "config": config})
        count = len(contents) if isinstance(contents, list) else 1
        if self.drop_one and count > 0:
            count -= 1
        # Give each vector a distinct first value so ordering can be checked.
        embeddings = [
            SimpleNamespace(values=[float(i + len(self.calls))] + [0.0] * (self.dim - 1))
            for i in range(count)
        ]
        return SimpleNamespace(embeddings=embeddings)


class FakeSession:
    """Stand-in for an async SQLAlchemy session that records transaction events."""

    def __init__(self) -> None:
        self.events: list[str] = []
        self.added: list[Chunk] = []

    def begin(self) -> Self:
        return self

    async def __aenter__(self) -> Self:
        self.events.append("begin")
        return self

    async def __aexit__(self, exc_type: type[BaseException] | None, *args: object) -> None:
        self.events.append("rollback" if exc_type else "commit")

    async def execute(self, stmt: Any) -> SimpleNamespace:
        self.events.append("delete")
        return SimpleNamespace(all=list)

    def add_all(self, items: list[Chunk]) -> None:
        self.events.append("add_all")
        self.added.extend(items)


# --- chunker ---


def test_split_text_line_windows_and_blank() -> None:
    """130 lines split into 3 overlapping windows; 60 lines make 1; blank text makes 0."""
    lines_130 = "\n".join(f"line {i}" for i in range(1, 131))
    chunks = split_text("a.py", lines_130)
    assert [(c.start_line, c.end_line) for c in chunks] == [(1, 60), (51, 110), (101, 130)]

    lines_60 = "\n".join(f"line {i}" for i in range(1, 61))
    assert [(c.start_line, c.end_line) for c in split_text("b.py", lines_60)] == [(1, 60)]

    assert split_text("empty.py", "   \n\n\t  ") == []


def test_chunk_repo_skips_unwanted_files_and_folders(tmp_path: Path) -> None:
    """Binary, non-UTF-8, oversized, locked, ignored-folder, and symlink files are skipped."""
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "main.py").write_text("def ok():\n    return True\n", encoding="utf-8")

    (tmp_path / "bin.dat").write_bytes(b"abc\x00def")
    (tmp_path / "bad_utf8.txt").write_bytes(b"\xff\xfe\xfd")
    (tmp_path / "big.txt").write_text("x" * (MAX_FILE_BYTES + 1), encoding="utf-8")
    (tmp_path / "package-lock.json").write_text("{}", encoding="utf-8")

    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "config").write_text("ignored", encoding="utf-8")
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "lib.js").write_text("ignored", encoding="utf-8")

    outside = tmp_path.parent / "secret.txt"
    outside.write_text("do not read", encoding="utf-8")
    (tmp_path / "link.txt").symlink_to(outside)

    chunks = chunk_repo(tmp_path)
    assert [c.path for c in chunks] == ["app/main.py"]


# --- cloner ---


def test_cloned_repo_rejects_unsafe_inputs_before_git(monkeypatch: pytest.MonkeyPatch) -> None:
    """Unsafe repo names or bad commit SHAs raise CloneError without running git."""
    called = False

    def fail_if_called(*args: Any, **kwargs: Any) -> None:
        nonlocal called
        called = True
        raise AssertionError("subprocess.run should not be called")

    monkeypatch.setattr(cloner.subprocess, "run", fail_if_called)

    with pytest.raises(CloneError), cloned_repo("--upload-pack=evil/repo"):
        pass
    with pytest.raises(CloneError), cloned_repo("owner/repo", commit_sha="not-a-40-hex-sha"):
        pass

    assert called is False


# --- embedder ---


async def test_embed_documents_batches_order_and_content(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """embed_documents sends batches of separate Content objects and preserves vector order."""
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")
    get_settings.cache_clear()
    embedder = Embedder(get_settings())
    fake_models = FakeAsyncModels()
    embedder.client = SimpleNamespace(aio=SimpleNamespace(models=fake_models))  # type: ignore[assignment]

    chunks = [CodeChunk(f"f{i}.py", 1, 1, f"x = {i}") for i in range(BATCH_SIZE + 2)]
    vectors = await embedder.embed_documents(chunks)

    assert len(vectors) == BATCH_SIZE + 2
    assert len(fake_models.calls) == 2
    assert len(fake_models.calls[0]["contents"]) == BATCH_SIZE
    assert len(fake_models.calls[1]["contents"]) == 2
    assert fake_models.calls[0]["contents"][0].parts[0].text == "title: f0.py | text: x = 0"
    assert vectors[0][0] < vectors[1][0]


async def test_embed_documents_rejects_wrong_count_or_dimensions(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """embed_documents raises EmbedderError when vector count or dimension does not match."""
    monkeypatch.setenv("GEMINI_API_KEY", "fake-key")
    get_settings.cache_clear()
    embedder = Embedder(get_settings())
    chunks = [CodeChunk("a.py", 1, 1, "a = 1"), CodeChunk("b.py", 1, 1, "b = 2")]

    embedder.client = SimpleNamespace(  # type: ignore[assignment]
        aio=SimpleNamespace(models=FakeAsyncModels(drop_one=True))
    )
    with pytest.raises(EmbedderError):
        await embedder.embed_documents(chunks)

    embedder.client = SimpleNamespace(  # type: ignore[assignment]
        aio=SimpleNamespace(models=FakeAsyncModels(dim=128))
    )
    with pytest.raises(EmbedderError):
        await embedder.embed_documents(chunks)


# --- indexer ---


async def test_index_repo_deletes_before_adding_and_returns_count(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """index_repo deletes old chunks before adding new ones and returns the stored count."""
    (tmp_path / "main.py").write_text("def hi():\n    return 1\n", encoding="utf-8")

    @contextmanager
    def fake_cloned_repo(repo: str, commit_sha: str | None = None):
        yield tmp_path, "a" * 40

    class FakeEmbedder:
        async def embed_documents(self, chunks: list[CodeChunk]) -> list[list[float]]:
            return [[0.2] * EMBEDDING_DIM for _ in chunks]

    monkeypatch.setattr(indexer, "cloned_repo", fake_cloned_repo)
    session = FakeSession()

    count = await index_repo(session, FakeEmbedder(), "owner/repo")  # type: ignore[arg-type]

    assert count == 1
    assert session.events == ["begin", "delete", "add_all", "commit"]
    assert session.added[0].repo == "owner/repo"
    assert session.added[0].path == "main.py"


async def test_index_repo_does_not_delete_when_embedding_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """If embed_documents raises, the database transaction never starts and nothing is deleted."""
    (tmp_path / "main.py").write_text("def hi():\n    return 1\n", encoding="utf-8")

    @contextmanager
    def fake_cloned_repo(repo: str, commit_sha: str | None = None):
        yield tmp_path, "a" * 40

    class FailingEmbedder:
        async def embed_documents(self, chunks: list[CodeChunk]) -> list[list[float]]:
            raise EmbedderError("API down")

    monkeypatch.setattr(indexer, "cloned_repo", fake_cloned_repo)
    session = FakeSession()

    with pytest.raises(EmbedderError):
        await index_repo(session, FailingEmbedder(), "owner/repo")  # type: ignore[arg-type]

    assert session.events == []
    assert session.added == []


# --- search ---


async def test_search_code_empty_query_skips_embedder() -> None:
    """Blank queries return [] without calling the embedder or database."""

    class FailingEmbedder:
        async def embed_query(self, text: str) -> list[float]:
            raise AssertionError("embed_query should not be called")

    session = FakeSession()
    assert await search_code(session, FailingEmbedder(), "owner/repo", "   ") == []  # type: ignore[arg-type]
    assert session.events == []


def test_search_statement_filters_excludes_orders_and_limits() -> None:
    """search_statement filters by repo, excludes EXCLUDED_PATHS, orders by distance, and limits."""
    stmt = search_statement("owner/repo", [0.1] * EMBEDDING_DIM, k=3)
    compiled = stmt.compile(dialect=postgresql.dialect())
    sql = str(compiled)
    params = list(compiled.params.values())

    assert "WHERE chunks.repo =" in sql
    assert "chunks.path NOT ILIKE" in sql
    assert "ORDER BY chunks.embedding <=>" in sql
    assert "LIMIT" in sql
    assert "owner/repo" in params
    assert 3 in params
    for pattern in EXCLUDED_PATHS:
        assert pattern in params
