"""Agent tool for finding similar past GitHub issues."""

from typing import Any


def build_search_query(repo: str, query: str, created_before: str | None = None) -> str:
    """Build a GitHub issue search query string, optionally capped before `created_before`."""
    parts = [f"repo:{repo}", "is:issue"]
    if created_before:
        parts.append(f"created:<{created_before[:10]}")
    terms = " ".join(query.split())[:120]
    if terms:
        parts.append(terms)
    return " ".join(parts)


async def get_issue_history(
    github: Any,
    installation_id: int,
    repo: str,
    query: str,
    *,
    created_before: str | None = None,
    limit: int = 5,
) -> list[dict[str, Any]]:
    """Return up to `limit` past issues in `repo` matching `query`."""
    if not query.strip():
        return []
    q = build_search_query(repo, query, created_before)
    items = await github.search_issues(installation_id, q, limit=limit)
    return [
        {
            "number": item.get("number"),
            "title": item.get("title"),
            "state": item.get("state"),
            "html_url": item.get("html_url"),
        }
        for item in items[:limit]
    ]
