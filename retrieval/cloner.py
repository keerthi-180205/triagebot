"""Download a repository's code into a temporary folder so it can be indexed.

Only public repositories for now, so no token is ever written to disk. The repository name comes
from a webhook, so it is checked before it is given to git, and git is run without a shell.
"""

import os
import re
import subprocess
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

# "owner/name", using only the characters GitHub allows. Rejects things like "--option" or "a;b".
REPO_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_.-]+")
# A full commit id: 40 hexadecimal characters.
SHA_PATTERN = re.compile(r"[0-9a-f]{40}")
GIT_TIMEOUT_S = 120


class CloneError(Exception):
    """The repository could not be downloaded."""


def run_git(args: list[str], cwd: Path | None = None) -> str:
    """Run one git command and return what it printed. Raise CloneError if it fails."""
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=GIT_TIMEOUT_S,
            # Fail instead of waiting for a password, for example on a private repository.
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise CloneError(f"git {args[0]} timed out") from exc

    if result.returncode != 0:
        raise CloneError(f"git {args[0]} failed: {result.stderr.strip()}")
    return result.stdout.strip()


@contextmanager
def cloned_repo(repo: str, commit_sha: str | None = None) -> Iterator[tuple[Path, str]]:
    """Download repo ("owner/name") and give back (folder, commit id). The folder is deleted after.

    Use it like this:
        with cloned_repo("owner/name") as (folder, sha):
            ...read the files...

    commit_sha downloads that exact commit, which the evaluation in step 6 needs.
    """
    if not REPO_PATTERN.fullmatch(repo):
        raise CloneError(f"Invalid repository name: {repo}")
    if commit_sha and not SHA_PATTERN.fullmatch(commit_sha):
        raise CloneError(f"Invalid commit SHA: {commit_sha}")

    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp) / "repo"
        run_git(["clone", "--depth", "1", "--", f"https://github.com/{repo}.git", str(folder)])
        if commit_sha:
            run_git(["fetch", "--depth", "1", "origin", commit_sha], cwd=folder)
            run_git(["checkout", "--detach", "FETCH_HEAD"], cwd=folder)
        sha = run_git(["rev-parse", "HEAD"], cwd=folder)
        yield folder, sha
