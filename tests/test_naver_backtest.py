"""verdict/market/backtest.py on made-up prices: no look-ahead, costs, and how the two daily tables are joined."""

import dataclasses
import sqlite3
from contextlib import closing

import numpy as np
import pandas as pd
import pytest

from verdict.backtest import costs, trend
from verdict.backtest.config import CASH_YIELD_DAILY
from verdict.market import backtest, naver, ranks as rs_ranks, rotation, rules, shares


def market(close: pd.DataFrame, opened: pd.DataFrame | None = None) -> shares.Market:
    opened = close if opened is None else opened
    volume = pd.DataFrame(1000.0, index=close.index, columns=close.columns)
    industry = pd.Series("업종", index=close.columns)
    return shares.Market("KR", opened, close, close, close, volume, close.iloc[:, 0], industry)


@pytest.fixture
def walk(monkeypatch):
    monkeypatch.setattr(backtest, "LIQUID", 10)
    monkeypatch.setattr(rs_ranks, "LIQUID", 10)
    monkeypatch.setattr(rotation, "LIQUID", 10)
    monkeypatch.setattr(rules, "LIQUID", 10)
    monkeypatch.setattr(shares, "LIQUID", 10)
    monkeypatch.setattr(rotation, "FEWEST_RATED", 10)
    monkeypatch.setattr(rules, "FEWEST_RATED", 10)
    monkeypatch.setattr(shares, "FEWEST_RATED", 10)
    days = pd.bdate_range("2020-01-01", periods=420)
    steps = np.random.default_rng(3).normal(0.0005, 0.02, (len(days), 12))
    return pd.DataFrame(100 * np.exp(steps.cumsum(axis=0)), index=days, columns=[f"S{i:02}" for i in range(12)])


def test_scores_run_from_1_to_99():
    ranks = rs_ranks.percentile(pd.DataFrame([[3.0, 1.0, 2.0, np.nan]]))
    assert ranks.iloc[0, :3].tolist() == [99, 1, 50]
    assert np.isnan(ranks.iloc[0, 3])


def test_a_breakout_needs_a_new_high_on_heavy_volume():
    close = pd.DataFrame({"A": [10.0] * 60 + [11.0, 11.0, 12.0]})
    volume = pd.DataFrame({"A": [100.0] * 60 + [200.0, 300.0, 120.0]})
    assert rotation.breaks_out(close, volume)["A"].tolist()[59:] == [False, True, False, False]  # tied high, then light volume


def test_weighted_rs_weighs_the_ranks_of_three_periods(walk):
    """A share far ahead over 12 months but flat for the last 6 loses to one that leads only lately."""
    close = walk.copy()
    close["early"] = 100.0
    close.iloc[:-130, close.columns.get_loc("early")] = 10.0
    close["late"] = close["S00"].where(close.index < close.index[-63], close["S00"] * 1.6)
    rs = rs_ranks.weighted(close).iloc[-1]
    assert rs["late"] > rs["early"]
    assert rs_ranks.percentile(trend.strength(close)).iloc[-1]["early"] > rs["early"]  # RS still rates it high
    assert rs_ranks.weighted(close.iloc[:252]).iloc[-1].isna().all()  # no year of prices yet


def test_a_share_outside_the_list_is_rated_as_if_it_joined(walk):
    alone = rs_ranks.Scale.of(walk.drop(columns="S00")).rate(walk["S00"])
    joined = rs_ranks.weighted(walk)["S00"]
    known = alone.dropna().index
    # Joining moves each of the two rankings by at most one place of eleven: under a point with 300 shares.
    assert len(known) > 100 and (alone[known] - joined[known]).abs().max() <= 2 * 98 / 11 + 1


def test_the_breakout_rule_buys_only_on_breakouts(walk):
    volume = walk * 0 + np.random.default_rng(5).lognormal(7, 0.5, walk.shape)
    m = dataclasses.replace(market(walk), volume=volume)
    plain, _ = rotation.market_panel(m, floor=1)
    broke, _ = rotation.market_panel(m, floor=1, breakout=True)
    assert 0 < broke.buyable.sum() < plain.buyable.sum()
    assert not (broke.buyable & ~rotation.breaks_out(walk, m.volume).to_numpy()).any()


def test_later_prices_do_not_change_a_decision(walk):
    signals = rules.targets(market(walk))
    day = list(signals)[-3]
    changed = walk.copy()
    changed.loc[changed.index > day] *= np.linspace(0.2, 5, 12)
    again = rules.targets(market(changed))[day]
    for name in ("rs", "rs_before", "month", "from_high", "rising", "industry"):
        pd.testing.assert_series_equal(getattr(signals[day], name), getattr(again, name))


def test_only_the_largest_of_that_day_are_ranked_and_chosen(walk):
    """A share outside the list then is not eligible, however large it is today."""
    size = pd.DataFrame(1.0, index=walk.index, columns=walk.columns)
    size.loc[size.index[:-60], "S00"] = 1001.0  # joined the list 60 sessions ago
    busy = market(walk)
    busy.volume["S00"] *= 1000  # the most traded, so only its size can keep it out
    m = dataclasses.replace(busy, size=size)
    signals = rules.targets(m)
    for day, s in signals.items():
        assert ("S00" in s.rs.index) == (size.at[day, "S00"] <= shares.LARGEST)
    assert all("S00" in s.rs.index for s in rules.targets(busy).values())
    panel, _ = rotation.market_panel(m, floor=1)
    assert not panel.buyable[:-60, walk.columns.get_loc("S00")].any()
    assert "industry" not in {row["key"] for row in rules.rules(m)["rows"]}  # no classification of the past is held


def test_a_delisted_share_is_sold_at_its_last_close():
    days = pd.bdate_range("2024-01-01", periods=5)
    close = pd.DataFrame({"A": [10.0, 10, 4, np.nan, np.nan]}, index=days)
    gone = pd.DataFrame({"A": [False, False, False, True, True]}, index=days)
    m = dataclasses.replace(market(close, close.where(~gone, close.ffill())), gone=gone)
    signal = rules.Signals(*[pd.Series(dtype=float)] * 6, market_up=True)
    plan = iter([["A"], []])
    nav, _ = rules.simulate(m, {days[0]: signal, days[3]: signal}, lambda s: next(plan), held=1)
    assert nav.iloc[-1] == pytest.approx(nav.iloc[0] * 0.4 * (1 - costs.BASE.sell), rel=1e-3)
    assert not rotation.market_panel(m)[0].intact[-1].any()  # the slot rule lets go of it too


def test_trades_happen_at_the_next_open_and_pay_costs_by_direction():
    days = pd.bdate_range("2024-01-01", periods=4)
    close = pd.DataFrame({"A": [10.0, 10, 12, 12], "B": [10.0, 10, 10, 10]}, index=days)
    opened = pd.DataFrame({"A": [10.0, 10, 11, 12], "B": [10.0, 10, 10, 10]}, index=days)
    signal = rules.Signals(*[pd.Series(dtype=float)] * 6, market_up=True)
    nav, _ = rules.simulate(market(close, opened), {days[1]: signal}, lambda s: ["A"], held=2)
    assert nav.index[0] == days[2]  # decided at the close of days[1]
    start = 1 + CASH_YIELD_DAILY
    left = start / (1 + costs.BASE.buy / 2)
    assert nav.iloc[0] == pytest.approx(left / 2 * 12 / 11 + left / 2)
    flat = pd.DataFrame(10.0, index=days, columns=["A", "B"])
    plan = iter([["A"], ["B"]])
    nav, _ = rules.simulate(market(flat), {days[0]: signal, days[1]: signal}, lambda s: next(plan), held=1)
    assert nav.iloc[-1] / nav.iloc[0] == pytest.approx((1 - costs.BASE.sell) / (1 + costs.BASE.buy))


def test_the_long_history_continues_into_the_nightly_prices(tmp_path, monkeypatch):
    monkeypatch.setattr(naver, "DB", tmp_path / "tables.sqlite")
    monkeypatch.setattr(naver, "HISTORY", tmp_path / "history.sqlite")
    with closing(sqlite3.connect(naver.HISTORY)) as db, db:
        db.execute("CREATE TABLE bars_1d_long (market, code, date, open, high, low, close, volume)")
        db.executemany("INSERT INTO bars_1d_long VALUES ('KR', '000001', ?, ?, ?, ?, ?, ?)",
                       [("2026-01-01", 80, 80, 80, 80, 1), ("2026-01-02", 100, 100, 100, 104, 1)])
    with closing(sqlite3.connect(naver.DB)) as db, db:
        db.execute("CREATE TABLE bars_1d (market, code, date, open, high, low, close, volume, adj_close)")
        db.executemany("INSERT INTO bars_1d VALUES ('KR', '000001', ?, ?, ?, ?, ?, ?, ?)",
                       [("2026-01-02", 100, 100, 100, 100, 1, 10), ("2026-01-05", 11, 11, 11, 11, 10, 11)])  # 10:1 split
    bars = naver.long_daily("KR")
    assert bars["close"].tolist() == pytest.approx([8, 10, 11])
    assert bars["volume"].tolist() == pytest.approx([10, 10, 10])


def test_a_missed_split_is_corrected_and_days_without_trading_are_left_out(tmp_path, monkeypatch):
    monkeypatch.setattr(naver, "DB", tmp_path / "tables.sqlite")
    monkeypatch.setattr(naver, "HISTORY", tmp_path / "history.sqlite")
    monkeypatch.setattr(naver, "BREAKS", tmp_path / "breaks.json")
    naver.BREAKS.write_text('{"ratios": {"US": {"DXCM": {"2022-06-13": 1.1}}}, "first": {"US": {"FISV": "2022-06-13"}}}')
    with closing(sqlite3.connect(naver.HISTORY)) as db, db:
        db.execute("CREATE TABLE bars_1d_long (market, code, date, open, high, low, close, volume)")
        db.executemany("INSERT INTO bars_1d_long VALUES ('US', ?, ?, ?, ?, ?, ?, ?)",
                       [("DXCM.O", "2022-06-09", 0, 0, 0, 0, 0), ("DXCM.O", "2022-06-10", 400, 400, 400, 400, 1),
                        ("DXCM.O", "2022-06-13", 110, 110, 110, 110, 4), ("FISV.O", "2022-06-10", 9, 9, 9, 9, 9),
                        ("FISV.O", "2022-06-13", 5, 5, 5, 5, 5)])
    with closing(sqlite3.connect(naver.DB)) as db, db:
        db.execute("CREATE TABLE bars_1d (market, code, date, open, high, low, close, volume, adj_close)")
    bars = naver.long_daily("US")
    assert bars.xs("DXCM", level="ticker")["close"].tolist() == pytest.approx([100, 110])
    assert bars.xs("DXCM", level="ticker")["volume"].tolist() == pytest.approx([4, 4])
    assert bars.xs("FISV", level="ticker")["close"].tolist() == [5]


def test_a_suspended_share_is_kept_until_it_trades_again():
    days = pd.bdate_range("2024-01-01", periods=6)
    close = pd.DataFrame({"A": 10.0, "B": 10.0}, index=days)
    opened = close.copy()
    opened.loc[days[3], "A"] = np.nan
    signal = rules.Signals(*[pd.Series(dtype=float)] * 6, market_up=True)
    plan = iter([["A"], ["B"]])
    nav, _ = rules.simulate(market(close, opened), {days[0]: signal, days[2]: signal}, lambda s: next(plan), held=1)
    assert nav.iloc[-1] == pytest.approx((1 + CASH_YIELD_DAILY) / (1 + costs.BASE.buy))  # bought once: A could not be sold for B
