"""scripts/naver_backtest.py on made-up prices: no look-ahead, costs, and how the two daily tables are joined."""
import sqlite3
from contextlib import closing

import naver_backtest as bt
import naver_data as nd
import numpy as np
import pandas as pd
import pytest
from backtest import costs
from backtest.config import CASH_YIELD_DAILY


def market(close: pd.DataFrame, opened: pd.DataFrame | None = None) -> bt.Market:
    opened = close if opened is None else opened
    volume = pd.DataFrame(1000.0, index=close.index, columns=close.columns)
    industry = pd.Series("업종", index=close.columns)
    return bt.Market("KR", opened, close, close, close, volume, close.iloc[:, 0], industry)


@pytest.fixture
def walk(monkeypatch):
    monkeypatch.setattr(bt, "LIQUID", 10)
    days = pd.bdate_range("2020-01-01", periods=420)
    steps = np.random.default_rng(3).normal(0.0005, 0.02, (len(days), 12))
    return pd.DataFrame(100 * np.exp(steps.cumsum(axis=0)), index=days, columns=[f"S{i:02}" for i in range(12)])


def test_scores_run_from_1_to_99():
    ranks = bt.percentile(pd.DataFrame([[3.0, 1.0, 2.0, np.nan]]))
    assert ranks.iloc[0, :3].tolist() == [99, 1, 50]
    assert np.isnan(ranks.iloc[0, 3])


def test_later_prices_do_not_change_a_decision(walk):
    signals = bt.targets(market(walk))
    day = list(signals)[-3]
    changed = walk.copy()
    changed.loc[changed.index > day] *= np.linspace(0.2, 5, 12)
    again = bt.targets(market(changed))[day]
    for name in ("rs", "rs_before", "month", "from_high", "rising", "industry"):
        pd.testing.assert_series_equal(getattr(signals[day], name), getattr(again, name))


def test_trades_happen_at_the_next_open_and_pay_costs_by_direction():
    days = pd.bdate_range("2024-01-01", periods=4)
    close = pd.DataFrame({"A": [10.0, 10, 12, 12], "B": [10.0, 10, 10, 10]}, index=days)
    opened = pd.DataFrame({"A": [10.0, 10, 11, 12], "B": [10.0, 10, 10, 10]}, index=days)
    signal = bt.Signals(*[pd.Series(dtype=float)] * 6, market_up=True)
    nav, _ = bt.simulate(market(close, opened), {days[1]: signal}, lambda s: ["A"], held=2)
    assert nav.index[0] == days[2]  # decided at the close of days[1]
    start = 1 + CASH_YIELD_DAILY
    left = start / (1 + costs.BASE.buy / 2)
    assert nav.iloc[0] == pytest.approx(left / 2 * 12 / 11 + left / 2)
    flat = pd.DataFrame(10.0, index=days, columns=["A", "B"])
    plan = iter([["A"], ["B"]])
    nav, _ = bt.simulate(market(flat), {days[0]: signal, days[1]: signal}, lambda s: next(plan), held=1)
    assert nav.iloc[-1] / nav.iloc[0] == pytest.approx((1 - costs.BASE.sell) / (1 + costs.BASE.buy))


def test_the_long_history_continues_into_the_nightly_prices(tmp_path, monkeypatch):
    monkeypatch.setattr(nd, "DB", tmp_path / "tables.sqlite")
    monkeypatch.setattr(nd, "HISTORY", tmp_path / "history.sqlite")
    with closing(sqlite3.connect(nd.HISTORY)) as db, db:
        db.execute("CREATE TABLE bars_1d_long (market, code, date, open, high, low, close, volume)")
        db.executemany("INSERT INTO bars_1d_long VALUES ('KR', '000001', ?, ?, ?, ?, ?, ?)",
                       [("2026-01-01", 80, 80, 80, 80, 1), ("2026-01-02", 100, 100, 100, 104, 1)])
    with closing(sqlite3.connect(nd.DB)) as db, db:
        db.execute("CREATE TABLE bars_1d (market, code, date, open, high, low, close, volume, adj_close)")
        db.executemany("INSERT INTO bars_1d VALUES ('KR', '000001', ?, ?, ?, ?, ?, ?, ?)",
                       [("2026-01-02", 100, 100, 100, 100, 1, 10), ("2026-01-05", 11, 11, 11, 11, 10, 11)])  # 10:1 split
    bars = nd.long_daily("KR")
    assert bars["close"].tolist() == pytest.approx([8, 10, 11])
    assert bars["volume"].tolist() == pytest.approx([10, 10, 10])


def test_a_missed_split_is_corrected_and_days_without_trading_are_left_out(tmp_path, monkeypatch):
    monkeypatch.setattr(nd, "DB", tmp_path / "tables.sqlite")
    monkeypatch.setattr(nd, "HISTORY", tmp_path / "history.sqlite")
    monkeypatch.setattr(nd, "BREAKS", tmp_path / "breaks.json")
    nd.BREAKS.write_text('{"ratios": {"US": {"DXCM": {"2022-06-13": 1.1}}}, "first": {"US": {"FISV": "2022-06-13"}}}')
    with closing(sqlite3.connect(nd.HISTORY)) as db, db:
        db.execute("CREATE TABLE bars_1d_long (market, code, date, open, high, low, close, volume)")
        db.executemany("INSERT INTO bars_1d_long VALUES ('US', ?, ?, ?, ?, ?, ?, ?)",
                       [("DXCM.O", "2022-06-09", 0, 0, 0, 0, 0), ("DXCM.O", "2022-06-10", 400, 400, 400, 400, 1),
                        ("DXCM.O", "2022-06-13", 110, 110, 110, 110, 4), ("FISV.O", "2022-06-10", 9, 9, 9, 9, 9),
                        ("FISV.O", "2022-06-13", 5, 5, 5, 5, 5)])
    with closing(sqlite3.connect(nd.DB)) as db, db:
        db.execute("CREATE TABLE bars_1d (market, code, date, open, high, low, close, volume, adj_close)")
    bars = nd.long_daily("US")
    assert bars.xs("DXCM", level="ticker")["close"].tolist() == pytest.approx([100, 110])
    assert bars.xs("DXCM", level="ticker")["volume"].tolist() == pytest.approx([4, 4])
    assert bars.xs("FISV", level="ticker")["close"].tolist() == [5]


def test_a_suspended_share_is_kept_until_it_trades_again():
    days = pd.bdate_range("2024-01-01", periods=6)
    close = pd.DataFrame({"A": 10.0, "B": 10.0}, index=days)
    opened = close.copy()
    opened.loc[days[3], "A"] = np.nan
    signal = bt.Signals(*[pd.Series(dtype=float)] * 6, market_up=True)
    plan = iter([["A"], ["B"]])
    nav, _ = bt.simulate(market(close, opened), {days[0]: signal, days[2]: signal}, lambda s: next(plan), held=1)
    assert nav.iloc[-1] == pytest.approx((1 + CASH_YIELD_DAILY) / (1 + costs.BASE.buy))  # bought once: A could not be sold for B
