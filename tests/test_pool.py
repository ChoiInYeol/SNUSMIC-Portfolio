"""The list POOL: who may be bought on a day, under which ticker, at whose prices, and which index decides for it."""

import sqlite3
from contextlib import closing

import numpy as np
import pandas as pd
import pytest

from verdict import lake
from verdict.factory import panel, spec
from verdict.factory.expr import Formulas
from verdict.market import members, naver, us_members
from verdict.prices import indices


@pytest.fixture
def private(tmp_path, monkeypatch):
    """The two private databases with Korean lists only; the American past is in the committed file."""
    for name, rows in (("INDEX", [("KOSPI200", "2026-06-30", "000001"), ("KOSPI200", "2026-09-30", "000002")]),
                       ("DB", [("KOSPI200", "2026-12-16", "000003"), ("KOSDAQ150", "2026-12-16", "000004"), ("SP500", "2026-12-16", "OLD.N"), ("SP500", "2026-12-28", "BRKb"), ("SP500", "2026-12-28", "NEW.O")])):
        monkeypatch.setattr(naver, name, tmp_path / f"{name}.sqlite")
        with closing(sqlite3.connect(tmp_path / f"{name}.sqlite")) as db, db:
            db.execute("CREATE TABLE index_members (index_name, date, code)")
            db.executemany("INSERT INTO index_members VALUES (?, ?, ?)", rows)


def test_a_list_holds_from_its_day_until_the_next(private):
    days = pd.DatetimeIndex(["2026-06-29", "2026-06-30", "2026-09-29", "2026-09-30", "2026-12-15", "2026-12-16"])
    inside = members.inside(days, ["KR_000001", "KR_000002", "KR_000003", "KR_999999"])
    assert inside.T.tolist() == [[False, True, True, False, False, False], [False, False, False, True, True, False], [False] * 5 + [True], [False] * 6]


def test_the_evenings_lists_go_on_where_the_file_ends(private):
    lists = members.lists("SP500")
    assert min(lists) == pd.Timestamp("2017-01-01") and lists[pd.Timestamp("2026-12-28")] == {"US_BRK-B", "US_NEW"}
    assert not any("US_OLD" in shares for shares in lists.values())  # a private list of a day the file speaks of
    assert "US_NVDA" in members.on("2026-12-25")["SP500"] and members.on("2026-12-28")["SP500"] == {"US_BRK-B", "US_NEW"}


def test_a_ticker_another_company_took_over_is_not_the_old_member():
    """21st Century Fox gave FOX to the new Fox, and Ingersoll-Rand gave IR to Gardner Denver when it became Trane (TT)."""
    lists = us_members.lists("SP500")

    def on(day):
        return lists[max(start for start in lists if start <= pd.Timestamp(day))]
    assert "US_TFCF" in on("2019-03-18") and "US_FOX" not in on("2019-03-18") and "US_FOX" in on("2019-03-19")
    assert "US_TT" in on("2020-03-02") and "US_IR" not in on("2020-03-02") and {"US_TT", "US_IR"} <= on("2020-03-03")
    assert "US_META" in on("2018-01-02") and "US_FB" not in on("2018-01-02")  # a new name is the same company
    assert 495 < min(map(len, lists.values())) and max(map(len, lists.values())) < 510


def bars(rows):
    return pd.DataFrame([{"date": pd.Timestamp(day), "ticker": ticker, "open": price, "high": price, "low": price, "close": price, "volume": volume} for ticker, day, price, volume in rows])


def test_two_sources_meet_without_a_jump(tmp_path, monkeypatch):
    """Naver lacks the first day of A and has split it two for one since Yahoo was asked."""
    monkeypatch.setattr(naver, "long_daily", lambda market: bars([("A", "2026-12-17", 50, 20), ("A", "2026-12-18", 55, 20), ("A", "2026-12-21", 60, 20), ("B", "2026-12-18", 7, 1)]).set_index(["date", "ticker"]))
    monkeypatch.setattr(lake, "US_MEMBER_BARS", tmp_path / "bars.parquet")
    bars([("A", "2026-12-16", 90, 10), ("A", "2026-12-17", 100, 10), ("A", "2026-12-18", 110, 10), ("C", "2026-12-18", 5, 1)]).to_parquet(lake.US_MEMBER_BARS)
    joined = us_members.bars()
    assert joined["close"].unstack("ticker")["A"].tolist() == [45, 50, 55, 60] and joined["volume"].unstack("ticker")["A"].tolist() == [20, 20, 20, 20]
    assert joined["close"].unstack("ticker")[["B", "C"]].iloc[2].tolist() == [7, 5]


def test_the_price_of_a_merger_is_no_loss_and_a_dividend_stays():
    days = pd.bdate_range("2018-07-06", periods=4)
    answer = pd.DataFrame({"Open": [100.0, 100, 20, 20], "High": [100.0, 100, 20, 20], "Low": [100.0, 100, 20, 20], "Close": [100.0, 100, 20, 19], "Volume": 1.0, "Dividends": [0, 0, 80, 1], "Stock Splits": 0.0}, index=days)
    assert us_members.without_payouts(answer)["close"].tolist() == pytest.approx([20, 20, 20, 19])
    spun_off = answer.assign(**{"Stock Splits": [0, 0, 5.0, 0]})  # Yahoo has the earlier closes on the new footing already
    assert us_members.without_payouts(spun_off)["close"].tolist() == [100, 100, 20, 19]


@pytest.fixture
def pool(monkeypatch):
    """Korea rests on 2017-05-03. KR_1 and KR_2 leave the KOSPI 200 on 2017-06-30; KR_2 and US_R have a report."""
    days = pd.bdate_range("2016-01-04", "2018-12-28")
    seoul = days[days != "2017-05-03"]
    kospi, sp500 = pd.Series(np.linspace(1900, 2100, len(seoul)), index=seoul), pd.Series(np.linspace(2000, 2600, len(days)), index=days)
    names = ["KR_1", "KR_2", "KR_3", "US_M", "US_R"]
    price = pd.DataFrame({s: np.linspace(100, 200, len(days)) for s in names}, index=days)
    price.loc["2017-05-03", names[:3]] = np.nan
    lists = {"KOSPI200": {"2016-01-04": {"KR_1", "KR_2", "KR_3"}, "2017-06-30": {"KR_3"}}, "SP500": {"2016-01-04": {"US_M"}}, "KOSDAQ150": {}, "NASDAQ100": {}}
    reports = pd.DataFrame({"school": "SMIC", "share": ["US_R", "KR_2"], "day": pd.to_datetime(["2016-03-02", "2017-03-02"]), "stated_upside_pct": 50.0, "target_price": 500.0})
    monkeypatch.setattr(members, "lists", lambda index: {pd.Timestamp(day): shares for day, shares in lists[index].items()})
    monkeypatch.setattr(members, "on", lambda day: {"KOSPI200": {"KR_3"}})
    for name, value in (("level", kospi), ("total", kospi)):
        monkeypatch.setattr(members, name, lambda index, value=value: value)
    for name, value in (("load_kospi", kospi), ("load_kospi_total_return", kospi), ("load_sp500", sp500), ("load_usdkrw", pd.Series(1000.0, index=days))):
        monkeypatch.setattr(indices, name, lambda value=value: value)
    monkeypatch.setattr(panel, "buy_reports", lambda: reports)
    monkeypatch.setattr(members, "prices", lambda shares, on, files: {f: price[shares] for f in ("open", "high", "low", "close")} | {"volume": price[shares].notna() * 10.0})
    monkeypatch.setattr(panel, "_parked", lambda days, index: {"cash": np.zeros(len(days))})
    return panel._pool()


def test_a_share_that_leaves_its_index_stays_only_with_a_report(pool):
    plan = spec.load("dual-momentum").plan()
    formulas = Formulas(pool.fields, pool.member)
    may, leaves = pool.member & formulas.test(plan.filters[0]), pool.days.searchsorted(pd.Timestamp("2017-06-30"))
    at = {share: j for j, share in enumerate(pool.shares)}
    assert may[leaves - 1, [at["KR_1"], at["KR_2"], at["KR_3"]]].all() and may[leaves:, at["KR_3"]].all()
    assert not may[leaves:, at["KR_1"]].any()
    reported = pool.days.searchsorted(pd.Timestamp("2017-03-02"))
    assert may[:reported + 379, at["KR_2"]].all() and not may[reported + 379:, at["KR_2"]].any()  # 378 sessions of either country


def test_american_shares_count_from_2017(pool):
    at, new_year = {share: j for j, share in enumerate(pool.shares)}, pool.days.searchsorted(pd.Timestamp("2017-01-01"))
    for share in ("US_M", "US_R"):  # by the index and by a report
        assert not pool.member[:new_year, at[share]].any() and pool.member[new_year, at[share]]


def test_each_share_follows_the_index_of_its_country(pool):
    home, rest = pool.fields["home"], pool.days.searchsorted(pd.Timestamp("2017-05-03"))
    kospi, sp500 = home[:, pool.shares.index("KR_1")], home[:, pool.shares.index("US_M")]
    assert (home[:, :3] == kospi[:, None]).all() and (home[:, 3:] == sp500[:, None]).all() and sp500[0] == 2000 and kospi[0] == 1900
    assert kospi[rest] == kospi[rest - 1] < kospi[rest + 1] and sp500[rest - 1] < sp500[rest]  # Seoul had the day off
    assert pool.fields["close"][rest, 0] == pool.fields["close"][rest - 1, 0] and not pool.trade_open[rest, 0] > 0


def test_the_strategy_asks_only_for_what_the_list_has(pool):
    """And its own country's index decides, not a [market] for all."""
    plan = spec.load("dual-momentum").plan()
    assert (plan.universe, plan.market, plan.hold, plan.size, plan.keep, plan.parked, plan.after) == ("POOL", None, 20, 0.05, 1.5, "allweather", (0, 5, 10, 15))
    formulas = Formulas(pool.fields, pool.member)
    assert all(formulas.test(text).shape == pool.member.shape for text in plan.filters) and np.isfinite(formulas(plan.score)[-1]).all()
    reports = spec.load("steady-reports").plan()
    assert plan.score == reports.score and plan.filters[2:] == reports.filters[1:]


def test_a_window_counts_the_sessions_of_a_shares_own_market():
    """A 50-day average has to be the one on any chart, though the list has days on which only the other market traded."""
    rng = np.random.default_rng(5)
    groups = [(np.sort(rng.choice(300, 280, replace=False)), columns) for columns in (np.array([0, 1]), np.array([2, 3]))]
    prices = pd.DataFrame(100 * np.exp(rng.normal(0, 0.02, (300, 4)).cumsum(axis=0)))
    alone = [prices.loc[rows, columns] for rows, columns in groups]
    wide = pd.concat([own.reindex(prices.index).ffill() for own in alone], axis=1)
    formulas = Formulas({"close": wide.to_numpy(), "index": wide[[0]].to_numpy()}, np.ones(wide.shape, bool), sessions=groups)
    for text, window in (("mean(close, 50)", lambda x: x.rolling(50).mean()), ("change(close, 63)", lambda x: x / x.shift(63) - 1), ("max(close, 100)", lambda x: x.rolling(100).max())):
        wanted = pd.concat([window(own).reindex(prices.index).ffill() for own in alone], axis=1)
        np.testing.assert_allclose(formulas(text), wanted.to_numpy(), rtol=1e-6, err_msg=text)
    np.testing.assert_array_equal(formulas("mean(index, 50)")[:, 0], formulas("mean(close, 50)")[:, 0])  # the whole list's index is the first market's
