"""Run the watchlist, judge each issue, write a Markdown digest.

Usage:
    python -m issue_scout                 # writes digest.md
    python -m issue_scout --out today.md --days 7
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

import yaml

from .github import GitHub, RateLimited
from .rules import claim_comment, judge, scope_score


def load_watchlist(path: str) -> list[dict]:
    """Merge each repo's settings over the defaults."""
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    defaults = data.get("defaults", {})
    repos = []
    for entry in data["repos"]:
        cfg = {**defaults, **entry}
        # skip_labels add up instead of replacing, so defaults always apply.
        cfg["skip_labels"] = list(defaults.get("skip_labels", [])) + list(entry.get("skip_labels", []))
        repos.append(cfg)
    return repos


def scout(repos: list[dict], gh: GitHub, log=print) -> tuple[list[dict], list[dict], list[str]]:
    picks, misses, errors = [], [], []
    for cfg in repos:
        repo = cfg["name"]
        try:
            items = gh.search_issues(repo, cfg["labels"], cfg.get("days", 14))
        except RateLimited as e:
            errors.append(f"{repo}: GitHub rate limit ({e}). Stopped early.")
            break  # every later call would fail too
        except Exception as e:  # one broken repo should not sink the run
            errors.append(f"{repo}: {e}")
            continue
        log(f"{repo}: {len(items)} candidate(s)")
        for issue in items:
            try:
                comments = gh.comments(repo, issue["number"])
                timeline = gh.timeline(repo, issue["number"])
            except RateLimited as e:
                errors.append(f"{repo}#{issue['number']}: rate limit ({e})")
                return picks, misses, errors
            v = judge(issue, comments, timeline, cfg)
            row = {
                "repo": repo,
                "number": issue["number"],
                "title": issue["title"],
                "url": issue["html_url"],
                "created": issue["created_at"][:10],
                "comments": issue.get("comments", 0),
                "labels": [lb["name"] for lb in issue.get("labels", [])],
                "score": scope_score(issue["title"], issue.get("body") or ""),
                "reasons": v.reasons,
                "notes": v.notes,
                "claim": claim_comment(cfg),
            }
            (picks if v.keep else misses).append(row)
    # Best first: clearer scope, then newer.
    picks.sort(key=lambda r: (r["score"], r["created"]), reverse=True)
    return picks, misses, errors


def render(picks: list[dict], misses: list[dict], errors: list[str]) -> str:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    out = [f"# Issue Scout digest, {now}", ""]
    if errors:
        out += ["> **Heads up:** some repos could not be checked:", ""]
        out += [f"> - {e}" for e in errors] + [""]
    if picks:
        out += [f"## {len(picks)} unclaimed pick(s), best first", ""]
        for i, p in enumerate(picks, 1):
            flag = "  **Claim this one fastest.**" if i == 1 else ""
            out += [
                f"### {i}. [{p['repo']}#{p['number']}]({p['url']}): {p['title']}{flag}",
                f"- Opened {p['created']} · {p['comments']} comment(s) · labels: {', '.join(p['labels'])}",
                f"- Scope score: {p['score']} (higher means it looks smaller and clearer)",
            ]
            out += [f"- Note: {n}" for n in p["notes"]]
            out += ["- Claim comment:", "", "  ```", f"  {p['claim']}", "  ```", ""]
        out += ["Before claiming, open the issue and confirm the finish line yourself. "
                "The tool checks claims and PRs, not whether the work is already done.", ""]
    else:
        out += ["## No unclaimed picks today", "", "Nothing on the watchlist passed every check.", ""]
    if misses:
        out += ["## Near misses (and why they failed)", ""]
        for m in sorted(misses, key=lambda r: r["created"], reverse=True):
            out.append(f"- [{m['repo']}#{m['number']}]({m['url']}) {m['title']}: {'; '.join(m['reasons'])}")
        out.append("")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Find fresh, unclaimed beginner issues.")
    ap.add_argument("--watchlist", default="watchlist.yaml")
    ap.add_argument("--out", default="digest.md")
    ap.add_argument("--days", type=int, help="override the look-back window")
    args = ap.parse_args(argv)

    repos = load_watchlist(args.watchlist)
    if args.days:
        for r in repos:
            r["days"] = args.days
    gh = GitHub()
    if not gh.token:
        print("No GITHUB_TOKEN set: running slowly on the 60-requests/hour limit.", file=sys.stderr)
    picks, misses, errors = scout(repos, gh, log=lambda m: print(m, file=sys.stderr))
    Path(args.out).write_text(render(picks, misses, errors), encoding="utf-8")
    print(f"{len(picks)} pick(s), {len(misses)} near miss(es) -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
