"""verdict/market/index_trend.py: who was in the index then, when the rule holds shares, and what it earns."""

import datetime as dt
import sqlite3
from contextlib import closing

import numpy as np
import pandas as pd
import pytest

from verdict import lake
from verdict.backtest import costs
from verdict.market import index_trend, members, naver, rules
from verdict.prices import calendars, marcap


@pytest.fixture
def stored(tmp_path, monkeypatch):
    monkeypatch.setattr(naver, "INDEX", tmp_path / "index.sqlite")
    monkeypatch.setattr(naver, "DB", tmp_path / "tables.sqlite")
    with closing(sqlite3.connect(naver.INDEX)) as db, db:
        db.execute("CREATE TABLE index_members (index_name, date, code)")
        db.executemany("INSERT INTO index_members VALUES ('KOSPI200', ?, ?)",
                       [("2026-06-30", "000001"), ("2026-06-30", "000002"), ("2026-09-30", "000002"), ("2026-09-30", "000003")])
        db.execute("CREATE TABLE index_levels (index_name, date, close)")
        db.executemany("INSERT INTO index_levels VALUES ('KOSPI200', ?, ?)", [("2026-12-21", 400.0), ("2026-12-22", 410.0)])
    with closing(sqlite3.connect(naver.DB)) as db, db:
        db.execute("CREATE TABLE index_members (index_name, date, code)")
        db.executemany("INSERT INTO index_members VALUES ('KOSPI200', ?, ?)", [("2026-09-15", "999999"), ("2026-12-23", "000003")])
        db.execute("CREATE TABLE bars_1d (market, code, date, close)")
        db.executemany("INSERT INTO bars_1d VALUES ('KR', '069500', ?, ?)", [("2026-12-22", 1000.0), ("2026-12-23", 1100.0)])


def test_each_list_holds_until_the_next_and_the_nightly_ones_follow_the_archive(stored):
    lists = members.members("KOSPI200")
    assert [str(day.date()) for day in lists] == ["2026-06-30", "2026-09-30", "2026-12-23"]  # nothing nightly before the archive ends
    days = pd.DatetimeIndex(["2026-06-29", "2026-06-30", "2026-09-29", "2026-09-30", "2026-12-23"])
    inside = members.belongs(lists, days, pd.Index(["000001", "000002", "000003"])) == 1
    assert inside["000001"].tolist() == [False, True, True, False, False]
    assert inside["000003"].tolist() == [False, False, False, True, True]


def test_the_level_goes_on_with_the_funds_moves(stored):
    level = members.level("KOSPI200")
    assert level.tolist() == pytest.approx([400, 410, 451])  # the fund rose 10% after the last level


@pytest.fixture
def evening(tmp_path, monkeypatch):
    """Two shares through Tuesday from the nightly load, and Wednesday's closes in the evening's price batch."""
    tuesday, wednesday = pd.Timestamp("2026-12-22"), pd.Timestamp("2026-12-23")
    bars = pd.DataFrame({name: [100.0, 40.0] for name in ("open", "high", "low", "close")} | {"volume": [10.0, 10.0]},
                        index=pd.MultiIndex.from_product([[tuesday], ["000001", "000002"]], names=["date", "ticker"]))
    batch = pd.DataFrame({"Code": ["000001", "000002"], "Date": wednesday, "Open": [51, 40], "High": [56, 44], "Low": [50, 40],
                          "Close": [55, 42], "Changes": [5, 2], "Volume": [200, 7]})  # the first split two for one: its base price is 50
    monkeypatch.setattr(marcap, "stored_recent", lambda: batch)
    monkeypatch.setattr(lake, "SILVER_PRICES", tmp_path)
    for name in members.STORED.values():
        pd.DataFrame({"close": [1000.0, 1100.0]}, index=pd.Index([tuesday, wednesday], name="date")).to_csv(tmp_path / f"{name}.csv")
    return bars, {index: pd.Series([400.0], index=[tuesday]) for index in members.FUNDS}, batch


def test_the_evenings_closes_carry_the_nightly_bars_on(evening):
    bars, levels, _ = evening
    after, moved = members.with_tonight(bars, levels, {"000001", "000002"})
    assert after["close"].xs(pd.Timestamp("2026-12-23"), level="date").to_dict() == {"000001": pytest.approx(110), "000002": pytest.approx(42)}
    assert after.loc[(pd.Timestamp("2026-12-23"), "000001"), ["high", "low", "volume"]].tolist() == pytest.approx([112, 100, 100])
    assert [level.tolist() for level in moved.values()] == [pytest.approx([400, 440])] * 2


def test_a_day_the_batch_holds_in_part_changes_nothing(evening, tmp_path, monkeypatch):
    bars, levels, batch = evening
    monkeypatch.setattr(marcap, "stored_recent", lambda: batch[:1])
    after, moved = members.with_tonight(bars, levels, {"000001", "000002"})
    assert after.equals(bars) and all(len(level) == 1 for level in moved.values())
    monkeypatch.setattr(marcap, "stored_recent", lambda: batch)
    (tmp_path / "IDX_KODEX150.csv").unlink()  # one index without its level: neither moves
    after, moved = members.with_tonight(bars, levels, {"000001", "000002"})
    assert after.equals(bars) and all(len(level) == 1 for level in moved.values())


def test_a_copy_taken_while_the_day_was_loading_takes_that_day_from_the_batch(evening):
    bars, levels, _ = evening
    wednesday = pd.Timestamp("2026-12-23")
    half = pd.concat([bars, 3 * bars[:1].set_axis(pd.MultiIndex.from_tuples([(wednesday, "000001")], names=bars.index.names))])
    after, moved = members.with_tonight(half, {index: pd.concat([own, pd.Series({wednesday: 1.0})]) for index, own in levels.items()}, {"000001", "000002"})
    assert after["close"].xs(wednesday, level="date").tolist() == pytest.approx([110, 42])
    assert [level.tolist() for level in moved.values()] == [pytest.approx([400, 440])] * 2


def test_the_month_end_decides_and_an_unfinished_month_does_not():
    days = pd.bdate_range("2024-01-01", "2025-03-14")
    index = pd.Series(np.linspace(100, 200, len(days)), index=days)
    index.loc["2025-02-26":] = 50.0  # falls through the average just before the February close
    on = index_trend.rising(index)
    assert on["2025-02-27"] == 1 and on["2025-02-28"] == 0 and on["2025-03-14"] == 0
    index.loc["2025-03-10":] = 500.0
    assert index_trend.rising(index)["2025-03-14"] == 0 and index_trend.rising(index, daily=True)["2025-03-14"] == 1


def test_a_switch_earns_from_the_second_day_and_pays_both_sides():
    days = pd.bdate_range("2024-01-01", periods=6)
    on = pd.Series([0.0, 1, 1, 1, 0, 0], index=days)
    nav = index_trend.switch(pd.Series(0.1, index=days), pd.Series(0.0, index=days), on)
    assert nav.iloc[2] == pytest.approx(1)  # decided on the second day, traded at the third close
    assert nav.iloc[3] == pytest.approx(1.1 - costs.BASE.buy - costs.BASE.park)


def test_only_strong_rising_shares_are_held():
    s = rules.Signals(pd.Series({"A": 99.0, "B": 90, "C": 70}), *[pd.Series(dtype=float)] * 3,
                      rising=pd.Series({"A": False, "B": True, "C": True}), industry=pd.Series(dtype=str), market_up=False)
    assert index_trend.strongest(s) == ["B"] and index_trend.strongest(s, 2, 0) == ["A", "B"]


def test_the_next_decision_is_a_month_end_still_ahead():
    assert calendars.month_end(dt.date(2026, 12, 22)) == dt.date(2026, 12, 30)  # the exchange is shut on the 31st
    assert calendars.month_end(dt.date(2026, 11, 30)) == dt.date(2026, 12, 30)


def test_the_column_reader_gives_what_adjusting_each_share_gives(tmp_path, monkeypatch):
    rows = pd.DataFrame(
        [("000001", "KOSPI", "2026-01-02", 104.0, 4.0), ("000001", "KOSPI", "2026-01-05", 54.0, 2.0),   # 2:1 split on the 5th
         ("000001", "KOSPI", "2026-01-06", 55.0, 1.0), ("000002", "KOSDAQ", "2026-01-05", 10.0, 0.0),
         ("000003", "KONEX", "2026-01-05", 10.0, 0.0)], columns=["Code", "Market", "Date", "Close", "Changes"])
    rows = rows.assign(Date=pd.to_datetime(rows["Date"]), Name="", Open=rows["Close"], High=rows["Close"], Low=rows["Close"], Volume=100, Marcap=5)
    monkeypatch.setattr(lake, "MARCAP_CACHE", tmp_path)
    rows[marcap.COLUMNS].to_parquet(tmp_path / "marcap-2026.parquet")
    marcap.year.cache_clear(); marcap._rows.cache_clear()
    held = marcap.panel(["000001", "000002", "000003"], dt.date(2026, 1, 1))
    one = marcap.adjust(marcap.quotes("000001", dt.date(2026, 1, 1), marcap.ARCHIVE_END))
    assert held["close"]["000001"].tolist() == one["close"].tolist() == [52, 54, 55]
    assert (held["close"]["000001"] * held["volume"]["000001"]).tolist() == pytest.approx([10400, 5400, 5500])
    assert "000003" not in held["close"] and np.isnan(held["close"]["000002"].iloc[0])
    marcap.year.cache_clear(); marcap._rows.cache_clear()
