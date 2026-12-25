"""Talking to the GitHub REST API, politely.

Why a token: without one GitHub allows 60 requests/hour and 10 searches/
minute, which a 15-repo watchlist burns through. A read-only token gives
5,000/hour and 30 searches/minute. The token is read from the
GITHUB_TOKEN environment variable and never written anywhere.
"""

from __future__ import annotations

import os
import time
from datetime import datetime, timedelta, timezone

import requests

API = "https://api.github.com"


class RateLimited(Exception):
    """GitHub refused us and waiting a bit did not help."""


class GitHub:
    def __init__(self, token: str | None = None, session: requests.Session | None = None):
        self.token = token if token is not None else os.environ.get("GITHUB_TOKEN")
        self.s = session or requests.Session()
        self.s.headers["Accept"] = "application/vnd.github+json"
        self.s.headers["X-GitHub-Api-Version"] = "2022-11-28"
        if self.token:
            self.s.headers["Authorization"] = f"Bearer {self.token}"
        # Space searches out so we stay under the per-minute search limit.
        self.search_gap = 2.2 if self.token else 6.5
        self._last_search = 0.0

    def _get(self, url: str, params: dict | None = None) -> requests.Response:
        """GET with one retry on rate limits (wait at most 60s, then give up)."""
        for attempt in range(2):
            r = self.s.get(url, params=params, timeout=30)
            limited = r.status_code in (403, 429) and (
                r.headers.get("X-RateLimit-Remaining") == "0" or "rate limit" in r.text.lower()
            )
            if not limited:
                r.raise_for_status()
                return r
            if attempt == 0:
                reset = int(r.headers.get("X-RateLimit-Reset", time.time() + 20))
                time.sleep(min(max(reset - time.time(), 5), 60))
        raise RateLimited(r.json().get("message", "rate limited"))

    def search_issues(self, repo: str, labels: list[str], days: int) -> list[dict]:
        wait = self.search_gap - (time.time() - self._last_search)
        if wait > 0:
            time.sleep(wait)
        self._last_search = time.time()
        since = (datetime.now(timezone.utc) - timedelta(days=days)).date().isoformat()
        # label:"a","b" means "has label a OR label b".
        label_q = ",".join(f'"{lb}"' for lb in labels)
        q = f"repo:{repo} is:issue is:open no:assignee updated:>={since} label:{label_q}"
        r = self._get(f"{API}/search/issues",
                      {"q": q, "sort": "created", "order": "desc", "per_page": 50})
        return r.json().get("items", [])

    def comments(self, repo: str, number: int) -> list[dict]:
        return self._paged(f"{API}/repos/{repo}/issues/{number}/comments")

    def timeline(self, repo: str, number: int) -> list[dict]:
        return self._paged(f"{API}/repos/{repo}/issues/{number}/timeline")

    def _paged(self, url: str, max_pages: int = 5) -> list[dict]:
        out, params = [], {"per_page": 100}
        for _ in range(max_pages):
            r = self._get(url, params)
            out.extend(r.json())
            nxt = r.links.get("next", {}).get("url")
            if not nxt:
                break
            url, params = nxt, None
        return out
