"""Split a repository's files into small pieces that can be embedded and searched.

Each piece keeps its file path and line numbers, so a search result can point to the exact place.
Plain Python: no network and no database.
"""

import os
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

CHUNK_LINES = 60
# Lines repeated at the start of the next piece, so code cut at a boundary is not lost.
OVERLAP_LINES = 10
# Larger files are usually generated or data, not code someone wrote.
MAX_FILE_BYTES = 200_000

SKIP_DIRS = {".git", "node_modules", "vendor", ".venv", "venv", "__pycache__", "dist", "build"}
SKIP_FILES = {
    "package-lock.json",
    "yarn.lock",
    "pnpm-lock.yaml",
    "poetry.lock",
    "uv.lock",
    "Cargo.lock",
}


@dataclass(frozen=True)
class CodeChunk:
    """One piece of a file. Line numbers start at 1 and include both ends."""

    path: str
    start_line: int
    end_line: int
    content: str


def split_text(path: str, text: str) -> list[CodeChunk]:
    """Cut one file's text into overlapping pieces of up to CHUNK_LINES lines."""
    lines = text.splitlines()
    chunks = []
    step = CHUNK_LINES - OVERLAP_LINES
    for start in range(0, len(lines), step):
        piece = lines[start : start + CHUNK_LINES]
        content = "\n".join(piece)
        end_line = start + len(piece)
        if content.strip():
            chunks.append(CodeChunk(path, start + 1, end_line, content))
        if end_line == len(lines):
            break
    return chunks


def read_text(path: Path) -> str | None:
    """Return the file's text, or None if the file should not be indexed."""
    if path.stat().st_size > MAX_FILE_BYTES:
        return None
    data = path.read_bytes()
    # A zero byte means a binary file such as an image. Postgres text cannot store it either.
    if b"\0" in data:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def iter_files(root: Path) -> Iterator[Path]:
    """Yield the files under root that are worth reading."""
    for folder, dirs, files in os.walk(root):
        # Change the list in place, so os.walk never enters the skipped folders.
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS)
        for name in sorted(files):
            if name in SKIP_FILES:
                continue
            path = Path(folder) / name
            # A repository could link to a private file on this computer. Never follow links.
            if path.is_symlink():
                continue
            yield path


def chunk_repo(root: Path) -> list[CodeChunk]:
    """Return the pieces of every indexable file in the repository."""
    chunks = []
    for file in iter_files(root):
        text = read_text(file)
        if text is None:
            continue
        # Store "app/main.py", not the temporary folder the repository was cloned into.
        relative = file.relative_to(root).as_posix()
        chunks.extend(split_text(relative, text))
    return chunks
