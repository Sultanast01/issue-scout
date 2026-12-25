"""Each test mirrors a real issue checked by hand on 25 Dec 2026."""

from issue_scout.rules import find_active_claim, is_reserved, judge, linked_prs, scope_score


def c(login, body, day="2026-12-20"):
    return {"user": {"login": login}, "body": body, "created_at": f"{day}T10:00:00Z"}


def issue(**kw):
    base = {"number": 1, "title": "DOC: fix example", "body": "", "labels": [],
            "assignee": None, "assignees": [], "created_at": "2026-12-20T10:00:00Z",
            "html_url": "https://github.com/o/r/issues/1", "comments": 0}
    base.update(kw)
    return base


# pandas #70086: bot unassigns, then someone else says /take -> still claimed
def test_pandas_take_after_bot_unassign_is_claimed():
    comments = [
        c("anilkumara9", "/take", "2026-10-26"),
        c("github-actions[bot]", "This issue has been automatically unassigned from "
          "@anilkumara9 ... it's now open for anyone else to claim", "2026-12-10"),
        c("Ajeet2611", "/take\nI would like to work on fixing the remaining links", "2026-12-17"),
    ]
    claim = find_active_claim(comments, ["/take"])
    assert claim["user"]["login"] == "Ajeet2611"


# pandas #72580: claim then bot unassign, nobody after -> free
def test_bot_unassign_frees_the_issue():
    comments = [c("Gautam0211", "/take"),
                c("github-actions[bot]", "automatically unassigned from @Gautam0211")]
    assert find_active_claim(comments, ["/take"]) is None


# Lightning #14301: "I'm working on this." plus an open PR
def test_working_on_this_and_open_pr():
    comments = [c("AtharvVhanalkar", "I'm working on this.")]
    timeline = [{"event": "cross-referenced", "source": {"issue": {
        "html_url": "https://github.com/x/y/pull/22402", "state": "open",
        "pull_request": {"merged_at": None}}}}]
    v = judge(issue(), comments, timeline, {})
    assert not v.keep
    assert any("claimed by @AtharvVhanalkar" in r for r in v.reasons)
    assert any("pull/22402" in r for r in v.reasons)


# DeskcommCRM #7033: the repo's own claim phrase
def test_deskcomm_eu_pego():
    assert find_active_claim([c("tadatrolai", "eu pego")], ["eu pego"]) is not None


# DeskcommCRM good-first-issues reserved for a first PR
def test_reserved_body_is_skipped():
    body = "**Reservada para o 1º PR** de quem ainda não contribuiu."
    assert is_reserved(body, [], ["Reservada para o 1º PR"])
    v = judge(issue(body=body), [], [], {"skip_if_body": ["Reservada para o 1º PR"]})
    assert "reserved for first-time contributors" in v.reasons


# lighteval #745: claimer says they won't open a PR -> released
def test_claimer_releasing_it():
    comments = [c("Harsh-16002", "I'd like to work on this, plan below."),
                c("Harsh-16002", "Pausing: I won't open a PR, leaving it for others.")]
    assert find_active_claim(comments) is None


# A question to a maintainer is not a claim
def test_question_is_not_a_claim():
    comments = [c("someone", "Is this still reproducible on main?")]
    assert find_active_claim(comments) is None


# A maintainer's offer is not a claim
def test_let_me_know_is_not_a_claim():
    assert find_active_claim([c("maint", "PRs welcome! Let me know if you want to take it.")]) is None


def test_claim_phrasings():
    for text in ["I would like to take this one", "Could I work on this?",
                 "Hi, can you assign it to me?", "/take"]:
        assert find_active_claim([c("u", text)], ["/take"]) is not None, text


def test_closed_unmerged_pr_does_not_block():
    timeline = [{"event": "cross-referenced", "source": {"issue": {
        "html_url": "u", "state": "closed", "pull_request": {"merged_at": None}}}}]
    assert linked_prs(timeline) == []


def test_merged_pr_blocks():
    timeline = [{"event": "cross-referenced", "source": {"issue": {
        "html_url": "u", "state": "closed", "pull_request": {"merged_at": "2026-12-01T00:00:00Z"}}}}]
    assert linked_prs(timeline)[0]["state"] == "merged"


# DeskcommCRM #7137 cites old PR #6961 as an example; that is not a fix
def test_pr_merged_before_issue_opened_is_ignored():
    timeline = [{"event": "cross-referenced", "source": {"issue": {
        "html_url": "https://github.com/x/y/pull/6961", "state": "closed",
        "pull_request": {"merged_at": "2026-12-24T09:07:40Z"}}}}]
    assert linked_prs(timeline, "2026-12-25T12:05:21Z") == []
    assert judge(issue(created_at="2026-12-25T12:05:21Z"), [], timeline, {}).keep


# A cross-reference from another repo's *issue* (not a PR) never blocks
def test_issue_cross_reference_is_not_a_pr():
    timeline = [{"event": "cross-referenced", "source": {"issue": {
        "html_url": "https://github.com/a/oss-issue-scout/issues/29", "state": "closed",
        "pull_request": None}}}]
    assert linked_prs(timeline) == []


def test_clean_issue_is_kept():
    assert judge(issue(), [c("maint", "Good catch, thanks for the report.")], [], {}).keep


def test_skip_label():
    v = judge(issue(labels=[{"name": "CUDA"}]), [], [], {"skip_labels": ["CUDA"]})
    assert not v.keep


def test_scope_score_prefers_small_clear_tasks():
    small = scope_score("Fix typo in docstring example", "Acceptance criteria: ...")
    big = scope_score("Refactor scheduler for GPU performance", "")
    assert small > big
