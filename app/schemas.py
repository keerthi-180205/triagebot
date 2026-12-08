"""Request models: the parts of GitHub's `issues` webhook payload that TriageBot uses.

GitHub sends far more fields than this. Pydantic ignores the extra ones, so list only what the
app needs.
"""

from pydantic import BaseModel


class Repository(BaseModel):
    """The repository the issue belongs to."""

    full_name: str


class Issue(BaseModel):
    """The issue that was opened."""

    number: int
    title: str
    body: str | None
    # GitHub always sends it. Used to search only for older issues.
    created_at: str | None = None


class Installation(BaseModel):
    """The GitHub App installation that sent the event."""

    id: int


class Sender(BaseModel):
    """Who triggered the event."""

    type: str


class IssueEvent(BaseModel):
    """The whole payload of an `issues` event."""

    action: str
    issue: Issue
    repository: Repository
    installation: Installation
    sender: Sender
