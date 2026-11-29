"""Talks to the GitHub API as the TriageBot GitHub App.

Login has two stages:
1. Sign a short-lived token (a JWT) with the app's private key: "I am this app".
2. Exchange it for an installation token, which can act on the repositories where the app is
   installed. It lasts one hour.

Never log tokens or the private key.
"""

import logging
import time
from pathlib import Path
from typing import Any

import httpx
import jwt

from common.config import Settings

logger = logging.getLogger(__name__)

API_URL = "https://api.github.com"


class GitHubError(Exception):
    """GitHub refused the request. Trying again will not help."""


class TransientError(Exception):
    """A temporary problem (network, rate limit, server error). Worth retrying."""


def app_jwt(app_id: str, private_key: str) -> str:
    """Create the short-lived token that proves "I am this GitHub App"."""
    now = int(time.time())
    payload = {"iat": now - 60, "exp": now + 540, "iss": app_id}
    return jwt.encode(payload, private_key, algorithm="RS256")


class GitHubClient:
    """The GitHub calls TriageBot needs. Create one when the worker starts."""

    def __init__(self, settings: Settings, http: httpx.AsyncClient) -> None:
        self.app_id = settings.github_app_id
        self.key_path = settings.github_private_key_path
        self.dry_run = settings.dry_run
        self.http = http
        # installation_id -> (token, time when we should fetch a new one)
        self._tokens: dict[int, tuple[str, float]] = {}

    async def _request(self, method: str, path: str, token: str, **kwargs: Any) -> httpx.Response:
        """Send one request to GitHub and turn failures into our two error types."""
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "triagebot",
        }
        try:
            response = await self.http.request(method, API_URL + path, headers=headers, **kwargs)
        except httpx.TransportError as exc:
            raise TransientError(f"Could not reach GitHub: {path}") from exc

        status = response.status_code
        message = f"GitHub returned {status} for {path}"
        # Temporary problems first: the last check would otherwise catch them as permanent.
        if status == 429 or status >= 500:
            raise TransientError(message)
        rate_limited = (
            response.headers.get("x-ratelimit-remaining") == "0"
            or "retry-after" in response.headers
        )
        if status == 403 and rate_limited:
            raise TransientError(message)
        if status >= 400:
            raise GitHubError(message)
        return response

    async def _installation_token(self, installation_id: int) -> str:
        """Return a token for one installation, reusing the cached one while it is fresh."""
        # TODO: if self._tokens has this id and its refresh time is later than time.time(),
        #   return the cached token
        # TODO: read the private key: Path(self.key_path).read_text()
        # TODO: call self._request("POST",
        #   f"/app/installations/{installation_id}/access_tokens",
        #   app_jwt(self.app_id, key))
        # TODO: token = response.json()["token"]; cache it with time.time() + 50 * 60
        #   (refresh before the hour is up); return it
        raise NotImplementedError

    async def list_comments(
        self, installation_id: int, repo: str, issue_number: int
    ) -> list[dict[str, Any]]:
        """Return the comments on an issue. repo is "owner/name"."""
        # TODO: get a token, then GET f"/repos/{repo}/issues/{issue_number}/comments"
        #   with params={"per_page": 100}; return response.json()
        raise NotImplementedError

    async def add_comment(
        self, installation_id: int, repo: str, issue_number: int, body: str
    ) -> None:
        """Post a comment on an issue. In dry-run mode, only log what would be posted."""
        # TODO: if self.dry_run: logger.info a message (repo and issue number) and return
        # TODO: get a token, then POST to the comments path with json={"body": body}
        raise NotImplementedError
