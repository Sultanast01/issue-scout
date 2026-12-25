"""End-to-end run with a fake GitHub, so no network or token is needed."""

from issue_scout.github import RateLimited
from issue_scout.scout import load_watchlist, render, scout


class FakeGitHub:
    def __init__(self, items, comments, timelines, fail_on=None):
        self.items, self.c, self.t, self.fail_on = items, comments, timelines, fail_on

    def search_issues(self, repo, labels, days):
        if repo == self.fail_on:
            raise RateLimited("API rate limit exceeded")
        return self.items.get(repo, [])

    def comments(self, repo, n):
        return self.c.get((repo, n), [])

    def timeline(self, repo, n):
        return self.t.get((repo, n), [])


def mk(n, title, body=""):
    return {"number": n, "title": title, "body": body, "labels": [{"name": "good first issue"}],
            "assignee": None, "assignees": [], "created_at": "2026-12-22T10:00:00Z",
            "html_url": f"https://github.com/a/b/issues/{n}", "comments": 1}


def test_end_to_end_digest():
    repos = [{"name": "a/b", "labels": ["good first issue"], "days": 14,
              "skip_labels": [], "claim_phrases": ["/take"]}]
    gh = FakeGitHub(
        items={"a/b": [mk(1, "Fix typo in docstring"), mk(2, "Broken link")]},
        comments={("a/b", 2): [{"user": {"login": "x"}, "body": "/take",
                                "created_at": "2026-12-23T00:00:00Z"}]},
        timelines={},
    )
    picks, misses, errors = scout(repos, gh, log=lambda m: None)
    assert [p["number"] for p in picks] == [1]
    assert misses[0]["reasons"] == ["claimed by @x on 2026-12-23"]
    md = render(picks, misses, errors)
    assert "Claim this one fastest" in md and "/take" in md and "Near misses" in md


def test_rate_limit_stops_and_reports():
    repos = [{"name": "a/b", "labels": ["x"], "skip_labels": []},
             {"name": "c/d", "labels": ["x"], "skip_labels": []}]
    picks, misses, errors = scout(repos, FakeGitHub({}, {}, {}, fail_on="a/b"), log=lambda m: None)
    assert errors and "rate limit" in errors[0]
    assert "could not be checked" in render(picks, misses, errors)


def test_watchlist_loads_and_merges_defaults():
    repos = load_watchlist("watchlist.yaml")
    deskcomm = next(r for r in repos if r["name"] == "melgarafael/DeskcommCRM")
    assert "eu pego" in deskcomm["claim_phrases"]
    assert "CUDA" in deskcomm["skip_labels"]          # inherited from defaults
    assert deskcomm["days"] == 14
    assert len(repos) == 15
