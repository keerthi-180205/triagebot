"""Download closed issues from a public repository, to become evaluation questions.

Writes one JSON object per line. `label` is left empty: you fill it in by hand later.
Reads public data only, without a token (GitHub allows 60 such requests an hour).

Use: python -m evals.collect pallets/click --limit 40
"""

import argparse
import json
from pathlib import Path
from typing import Any

import httpx

API_URL = "https://api.github.com"
DATASET_DIR = Path("evals/dataset")


def fetch_issues(http: httpx.Client, repo: str, limit: int) -> list[dict[str, Any]]:
    """Return up to `limit` closed issues of `repo`, newest first, without pull requests."""
    issues: list[dict[str, Any]] = []
    page = 1
    while len(issues) < limit:
        resp = http.get(
            f"{API_URL}/repos/{repo}/issues",
            params={"state": "closed", "per_page": 100, "page": page},
        )
        resp.raise_for_status()
        items = resp.json()
        if not items:
            break
        for issue in items:
            if "pull_request" not in issue:
                issues.append(issue)
        page += 1
    return issues[:limit]


def to_record(repo: str, issue: dict[str, Any]) -> dict[str, Any]:
    """Keep only the fields the evaluation needs."""
    return {
        "repo": repo,
        "number": issue["number"],
        "title": issue["title"],
        "body": issue.get("body") or "",
        "created_at": issue["created_at"],
        "label": "",
        "relevant_files": [],
        "base_sha": "",
    }


def main() -> None:
    """Read the command line, download the issues and save them."""
    parser = argparse.ArgumentParser(description="Collect closed issues for evaluation.")
    parser.add_argument("repo", help="Repository in owner/name format")
    parser.add_argument("--limit", type=int, default=40, help="How many issues to save")
    args = parser.parse_args()

    output = DATASET_DIR / f"raw_{args.repo.replace('/', '_')}.jsonl"
    if output.exists():
        # Never overwrite: you may already have typed labels into this file.
        raise SystemExit(f"{output} already exists. Delete or rename it first.")

    headers = {"Accept": "application/vnd.github+json", "User-Agent": "triagebot"}
    with httpx.Client(headers=headers, timeout=20) as http:
        issues = fetch_issues(http, args.repo, args.limit)

    with output.open("w", encoding="utf-8") as file:
        for issue in issues:
            file.write(json.dumps(to_record(args.repo, issue)) + "\n")
    print(f"Saved {len(issues)} issues to {output}")


if __name__ == "__main__":
    main()
