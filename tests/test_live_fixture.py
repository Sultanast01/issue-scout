"""Real API responses (trimmed) saved on 25 Dec 2026.

Why keep real data: hand-written fixtures only test what you thought of.
This file caught a bug the hand-written ones missed (old PRs cited as
examples were counted as fixes).
"""

import json
from pathlib import Path

import pytest

from issue_scout.rules import judge
from issue_scout.scout import load_watchlist

CASES = json.loads((Path(__file__).parent / "fixtures" / "deskcomm_live_2026-12-25.json").read_text("utf-8"))
CFG = next(r for r in load_watchlist("watchlist.yaml") if r["name"] == "melgarafael/DeskcommCRM")


@pytest.mark.parametrize("case", CASES, ids=lambda c: f"#{c['issue']['number']}")
def test_live_case(case):
    v = judge(case["issue"], case["comments"], case["timeline"], CFG)
    assert v.keep == (case["expect"] == "keep"), v.reasons
