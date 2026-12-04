"""Agent tool to apply labels and post a single triage comment on a GitHub issue."""

from typing import Any


def run_marker(run_id: int) -> str:
    """Hidden HTML marker embedded in comments so retries never comment twice."""
    return f"<!-- triagebot:run={run_id} -->"


async def post_comment_and_labels(
    github: Any,
    installation_id: int,
    repo: str,
    issue_number: int,
    run_id: int,
    labels: list[str],
    comment: str,
) -> dict[str, Any]:
    """Add `labels` to the issue and post `comment` once (unless already posted for `run_id`)."""
    if labels:
        await github.add_labels(installation_id, repo, issue_number, labels)

    if not comment.strip():
        return {"labels": labels, "commented": False}

    marker = run_marker(run_id)
    comments = await github.list_comments(installation_id, repo, issue_number)
    if any(marker in item.get("body", "") for item in comments):
        return {"labels": labels, "commented": False, "already_posted": True}

    await github.add_comment(installation_id, repo, issue_number, f"{comment}\n\n{marker}")
    return {"labels": labels, "commented": True}
