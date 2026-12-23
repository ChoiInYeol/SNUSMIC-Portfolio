"""Weekly industry and share history: finished weeks only, and a published past that daily runs only add to."""

import numpy as np
import pandas as pd

from verdict.market import history


def _bars(days: int, shares: int = 12, seed: int = 1) -> pd.DataFrame:
    dates = pd.bdate_range(end="2026-12-18", periods=days)
    rng = np.random.default_rng(seed)
    close = pd.DataFrame(100 * np.exp(rng.normal(0.0005, 0.02, (days, shares)).cumsum(axis=0)), index=dates, columns=[f"{i:06d}" for i in range(shares)])
    return close.stack().rename("close").rename_axis(["date", "ticker"]).to_frame()


INDUSTRY = pd.Series({f"{i:06d}": "반도체" if i < 6 else "제약" if i < 11 else "담배" for i in range(12)})


def test_a_week_counts_once_it_is_over():
    days = pd.DatetimeIndex(["2026-12-10", "2026-12-11", "2026-12-14", "2026-12-17"])
    assert [f"{d:%m-%d}" for d in history.week_ends(days)] == ["12-11"]
    # Friday 25 December is a holiday: that week ends on Thursday, and is known to be over on Monday.
    days = pd.DatetimeIndex(["2026-12-18", "2026-12-23", "2026-12-24", "2026-12-28"])
    assert [f"{d:%m-%d}" for d in history.week_ends(days)] == ["12-18", "12-24"]


def test_industries_of_five_or_more_shares_and_every_ranked_share_are_told():
    out = history.weekly(_bars(400), INDUSTRY)
    assert set(out["industries"]) == {"반도체", "제약"}  # 담배 has one member: its line would be that share's own
    assert all(len(series) == len(out["dates"]) for g in out["industries"].values() for series in g.values())
    assert {len(line) for line in out["shares"]["rs"].values()} == {2 * len(out["shares"]["dates"])}
    assert out["dates"][-1] == "2026-12-18"


def test_a_mean_return_is_told_only_for_weeks_in_which_five_shares_have_one():
    """From the mean of four and three known returns a reader could work out the fourth."""
    bars = _bars(520)
    listed = (bars.index.get_level_values("ticker") != "000010") | (bars.index.get_level_values("date") >= "2026-06-05")
    out = history.weekly(bars[listed], INDUSTRY)
    change = dict(zip(out["dates"], out["industries"]["제약"]["change"], strict=True))
    assert all((value is None) == (date <= "2026-06-05") for date, value in change.items()) and min(change) < "2026-06-05"
    assert None not in out["industries"]["반도체"]["change"]


def test_a_daily_run_adds_the_weeks_the_published_history_lacks_and_changes_none():
    bars = _bars(520)
    whole = history.weekly(bars, INDUSTRY)
    cut = pd.Timestamp(whole["dates"][-4])
    old = history.weekly(bars[bars.index.get_level_values("date") <= cut], INDUSTRY)
    recent = bars[bars.index.get_level_values("date") >= bars.index.get_level_values("date").unique()[-300]]
    grown = history.extended(old, history.weekly(recent, INDUSTRY))
    assert grown == whole


def test_a_new_industry_has_an_empty_past_and_a_dissolved_one_leaves():
    bars = _bars(520)
    old = history.weekly(bars[bars.index.get_level_values("date") <= "2026-12-04"], INDUSTRY)
    renamed = INDUSTRY.replace("제약", "바이오")
    grown = history.extended(old, history.weekly(bars, renamed))
    assert set(grown["industries"]) == {"반도체", "바이오"}
    assert grown["industries"]["바이오"]["rs"][:-2] == [None] * (len(grown["dates"]) - 2)
    assert grown["industries"]["바이오"]["rs"][-1] is not None
