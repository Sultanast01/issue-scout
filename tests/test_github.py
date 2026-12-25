"""The HTTP client, tested with a fake session (no network)."""

import pytest

from issue_scout import github as gh_mod
from issue_scout.github import GitHub, RateLimited


class Resp:
    def __init__(self, status, payload, headers=None):
        self.status_code, self._p, self.headers = status, payload, headers or {}
        self.text, self.links = str(payload), {}

    def json(self):
        return self._p

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)


class Session:
    def __init__(self, responses):
        self.responses, self.headers, self.calls = list(responses), {}, []

    def get(self, url, params=None, timeout=None):
        self.calls.append((url, params))
        return self.responses.pop(0)


LIMITED = Resp(403, {"message": "API rate limit exceeded"}, {"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "0"})


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(gh_mod.time, "sleep", lambda s: None)


def test_token_goes_in_header_not_url():
    s = Session([Resp(200, {"items": []})])
    GitHub(token="abc", session=s).search_issues("a/b", ["good first issue"], 14)
    assert s.headers["Authorization"] == "Bearer abc"
    assert "abc" not in str(s.calls)


def test_retries_once_then_succeeds():
    s = Session([LIMITED, Resp(200, {"items": [{"number": 1}]})])
    assert GitHub(token="", session=s).search_issues("a/b", ["x"], 14) == [{"number": 1}]


def test_gives_up_after_second_rate_limit():
    s = Session([LIMITED, LIMITED])
    with pytest.raises(RateLimited):
        GitHub(token="", session=s).search_issues("a/b", ["x"], 14)


def test_search_query_shape():
    s = Session([Resp(200, {"items": []})])
    GitHub(token="t", session=s).search_issues("a/b", ["good first issue", "docs"], 14)
    q = s.calls[0][1]["q"]
    assert q.startswith("repo:a/b is:issue is:open no:assignee updated:>=")
    assert 'label:"good first issue","docs"' in q
