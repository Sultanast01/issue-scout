# issue-scout

**Finds fresh, *unclaimed* beginner issues on the open-source repos you care about, and tells you why it skipped the rest.**

Sites like goodfirstissue.dev show issues by label. The hard part is everything after that: someone said `/take` yesterday, a PR is already open, or the issue is reserved for first-time contributors. issue-scout reads the comments and linked PRs so you don't have to, and gives you a short digest with a claim comment you can paste straight in.

```
$ python -m issue_scout
pandas-dev/pandas: 5 candidate(s)
melgarafael/DeskcommCRM: 10 candidate(s)
...
3 pick(s), 21 near miss(es) -> digest.md
```

See [`examples_digest.md`](examples_digest.md) for real output from 25 Dec 2026.

## What it checks

For every repo in [`watchlist.yaml`](watchlist.yaml), it searches open issues with beginner labels that were created or updated recently and have no assignee. Then, for each issue:

| Check | How |
|---|---|
| **Claimed in a comment?** | Matches claim phrases (`/take`, "I'd like to work on this", "assign me", plus each repo's own phrase like `eu pego`). A bot comment saying the person was *unassigned* releases the claim, and so does the claimer saying they won't continue. "Let me know if you want to take it" from a maintainer is *not* treated as a claim. |
| **PR already open or merged?** | Reads the issue timeline for cross-referenced PRs. Closed-unmerged PRs don't block. PRs merged *before* the issue was opened are ignored, since issues often cite an old PR as an example. |
| **Reserved?** | Skips issues whose body reserves them for first-time contributors (configurable per repo). |
| **Wrong kind of work?** | Skips labels you're not ready for (`CUDA`, `Build / CI`, `on hold`, …). |
| **Scope** | Ranks by a simple score: small-task words (`typo`, `docstring`, `example`) and a stated finish line ("acceptance criteria", "done when", "pronto quando") push an issue up, while `refactor`, `implement` and `GPU` push it down. |

Every rejected issue is listed under **Near misses** with *all* the reasons it failed, so you learn the patterns.

One thing it deliberately does not judge is whether the work is already done in the current code. Old docs issues are often fixed already, so check before you claim.

## Setup

```bash
git clone https://github.com/Sultanast01/issue-scout.git
cd issue-scout
pip install -r requirements.txt
```

**Get a token (recommended).** Without one, GitHub allows 60 requests/hour and a full watchlist won't finish. With one, you get 5,000/hour.

1. GitHub → Settings → Developer settings → **Fine-grained tokens** → Generate new token.
2. Repository access: **Public repositories (read-only)**. No other permissions needed.
3. Put it in your environment (never in a file you commit):

```bash
export GITHUB_TOKEN=github_pat_...        # macOS / Linux
$env:GITHUB_TOKEN = "github_pat_..."      # Windows PowerShell
```

## Usage

```bash
python -m issue_scout                      # writes digest.md
python -m issue_scout --days 7 --out today.md
python -m pytest                           # 26 tests, no network needed
```

Add a repo by adding two lines to `watchlist.yaml`:

```yaml
  - name: owner/repo
    claim_phrases: ["/assign"]   # optional: the repo's own claim rule
```

## Design notes

- `rules.py` is pure functions (data in, verdict out). That's why the tests run offline in under a second.
- `github.py` is the only file that talks to the network. It spaces out searches to respect GitHub's per-minute search limit, retries once on a rate limit, then stops and says so in the digest instead of guessing.
- `tests/fixtures/` holds trimmed **real** API responses. They caught a bug that hand-written tests missed (old PRs cited in an issue body were counted as fixes).

## Roadmap

- [ ] Replace the claim regexes with a small TF-IDF + logistic regression classifier trained on labelled real comments, and compare the two.
- [ ] GraphQL: fetch issue, comments and timeline in one request.
- [ ] Run daily with a scheduled GitHub Action and post the digest as an issue.
- [ ] Flag old docs issues whose target file changed since the issue was opened.
- [ ] Learn when each repo usually posts new issues (some post in batches at fixed times) and run the scout just after.

## License

MIT © 2026 Foyinsola Odekunle
