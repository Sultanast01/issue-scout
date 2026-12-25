"""The judgement rules: is an issue free, small, and not reserved?

Everything here is a pure function (data in, answer out, no network).
Why: pure functions are easy to test with saved examples, so you can
change a rule and know at once whether you broke something.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone

# Phrases people use to claim an issue. Each regex is matched against
# a lower-cased comment. Keep them specific: a false "claimed" only hides
# an issue, but a missed claim makes you step on someone's toes.
CLAIM_PATTERNS = [
    r"(^|\s)/take\b",
    # "let me" only counts when it is not "let me know ..." (maintainers say
    # "let me know if you want to take it", which is an offer, not a claim).
    r"\b(i'?d|i would|i will|i'?ll|i want to|i wanna|can i|could i|may i|let me(?! know))\b"
    r"[^.?!\n]{0,40}\b(work on|take|pick|handle|tackle|grab|fix|contribute to)\b",
    r"\bassign (it |this |this issue )?(to )?me\b",
    r"\b(i'?m|i am) (currently |already )?working on (this|it)\b",
    r"\bplease assign\b",
]

# Bots (like pandas' github-actions) post this when they drop a stale claim.
UNASSIGN_PATTERNS = [r"\bunassigned\b", r"open for anyone"]

# Text that marks an issue as reserved for first-time contributors.
RESERVED_PATTERNS = [
    r"first[- ]timers?[- ]only",
    r"reserved for (a )?(new|first[- ]time) contributors?",
]

# Rough scope signals in the title/body. These only rank; they never reject.
SMALL_WORDS = ["typo", "docstring", "example", "doc", "link", "translation",
               "missing", "wording", "clarify", "test", "label", "tooltip", "i18n"]
BIG_WORDS = ["refactor", "implement", "performance", "cuda", "gpu", "rfc",
             "redesign", "architecture", "migrate", "rewrite", "benchmark"]


@dataclass
class Verdict:
    keep: bool
    reasons: list[str] = field(default_factory=list)   # why it was rejected
    notes: list[str] = field(default_factory=list)     # useful context either way


def _is_bot(login: str) -> bool:
    return login.endswith("[bot]") or login.endswith("-bot")


def find_active_claim(comments: list[dict], extra_phrases: list[str] | None = None) -> dict | None:
    """Return the comment holding a live claim, or None.

    Walks comments oldest -> newest. A claim stays live until a bot comment
    says the person was unassigned (pandas does this after 7 days).
    Why oldest-first: the *latest* state is what matters, and a release
    only cancels claims made before it.
    """
    patterns = CLAIM_PATTERNS + [re.escape(p.lower()) for p in (extra_phrases or [])]
    live = None
    for c in comments:
        login = (c.get("user") or {}).get("login", "")
        text = (c.get("body") or "").lower()
        if _is_bot(login):
            if any(re.search(p, text) for p in UNASSIGN_PATTERNS):
                live = None
            continue
        if any(re.search(p, text) for p in patterns):
            live = c
        elif live and login == (live.get("user") or {}).get("login") and re.search(
            r"\b(won'?t|not going to|can'?t|no longer|unable to)\b.{0,40}\b(work|continue|pr|take)\b", text
        ):
            live = None  # the claimer released it themselves
    return live


def linked_prs(timeline: list[dict], issue_created: str | None = None) -> list[dict]:
    """PRs that mention this issue and are open or merged.

    A closed-but-unmerged PR does not block you (often the reason the
    issue is free again), so it is left out. So is a PR merged *before*
    the issue was opened: issues often cite an old PR as an example
    ("like #6961 did"), and that PR cannot be the fix. Found on live data
    from DeskcommCRM #7137.
    """
    out = []
    for e in timeline:
        if e.get("event") != "cross-referenced":
            continue
        src = (e.get("source") or {}).get("issue") or {}
        pr = src.get("pull_request")
        if not pr:
            continue
        merged_at = pr.get("merged_at")
        merged = bool(merged_at)
        if merged and issue_created and merged_at < issue_created:
            continue  # ISO-8601 UTC strings compare correctly as text
        if src.get("state") == "open" or merged:
            out.append({"url": src.get("html_url"), "state": "merged" if merged else "open"})
    return out


def is_reserved(body: str, labels: list[str], skip_if_body: list[str] | None = None) -> bool:
    text = (body or "").lower()
    if any(s.lower() in text for s in (skip_if_body or [])):
        return True
    if any(re.search(p, text) for p in RESERVED_PATTERNS):
        return True
    return any("first-timers-only" in label.lower() for label in labels)


def scope_score(title: str, body: str) -> int:
    """Higher = more likely small and beginner-sized. Crude on purpose."""
    text = f"{title} {body}".lower()
    score = sum(2 for w in SMALL_WORDS if w in text)
    score -= sum(3 for w in BIG_WORDS if w in text)
    if re.search(r"acceptance criteria|crit[ée]rios? de aceite|done when|pronto quando|- \[ \]", text):
        score += 3  # a stated finish line is the best sign of a clear scope
    return score


def judge(issue: dict, comments: list[dict], timeline: list[dict], repo_cfg: dict) -> Verdict:
    """Apply every rule and collect *all* reasons, not just the first.

    Why collect all: the digest shows near-misses with their reasons, so
    you learn what made each one fail instead of seeing nothing.
    """
    v = Verdict(keep=True)
    labels = [lb["name"] for lb in issue.get("labels", [])]

    if issue.get("assignee") or issue.get("assignees"):
        v.reasons.append("already assigned")

    bad = [lb for lb in labels if lb.lower() in {s.lower() for s in repo_cfg.get("skip_labels", [])}]
    if bad:
        v.reasons.append(f"skip label: {', '.join(bad)}")

    if is_reserved(issue.get("body", ""), labels, repo_cfg.get("skip_if_body")):
        v.reasons.append("reserved for first-time contributors")

    claim = find_active_claim(comments, repo_cfg.get("claim_phrases"))
    if claim:
        who = claim["user"]["login"]
        when = claim["created_at"][:10]
        v.reasons.append(f"claimed by @{who} on {when}")

    prs = linked_prs(timeline, issue.get("created_at"))
    if prs:
        v.reasons.append("has PR: " + ", ".join(f"{p['url']} ({p['state']})" for p in prs))

    created = datetime.fromisoformat(issue["created_at"].replace("Z", "+00:00"))
    age_days = (datetime.now(timezone.utc) - created).days
    if age_days > 365:
        v.notes.append(f"opened {age_days // 365}y ago: check the current code, it may be fixed already")

    v.keep = not v.reasons
    return v


def claim_comment(repo_cfg: dict) -> str:
    """A ready-to-paste claim in the repo's own style."""
    phrases = repo_cfg.get("claim_phrases") or []
    if "/take" in phrases:
        return "/take"
    if any("pego" in p for p in phrases):
        return "eu pego"
    return ("Hi! I'd like to work on this one. I'll keep the change small and "
            "focused, and open a PR soon. Please let me know if you'd rather "
            "it went a different way.")
