"""verdict/factory/history.py and track.py: the backtest up to the first published evening, then what was decided."""

import datetime as dt
import json

import numpy as np
import pandas as pd
import pytest

from verdict import lake
from verdict.backtest import allweather
from verdict.factory import history, live, panel, spec, study, track
from verdict.portfolio.universe import FUNDS
from verdict.prices import indices
from verdict.prices.calendars import is_trading_day
from verdict.site.strategy import build_nav

FILE = spec.load(live.FOLLOWED)
PLAN = FILE.plan()
DAYS = pd.DatetimeIndex([day for day in pd.bdate_range("2023-01-02", "2025-12-30") if is_trading_day(day.date(), "KR") or is_trading_day(day.date(), "US")])
SEOUL, NEW_YORK = (DAYS[[is_trading_day(day.date(), market) for day in DAYS]] for market in ("KR", "US"))


def swing(days: pd.DatetimeIndex, late: float) -> pd.Series:
    """An index that is above its 100-day average about half of the time."""
    return pd.Series(100 * np.exp(0.3 * np.sin(2 * np.pi * (days.dayofyear / 365 + (days.year - 2023) - late))), index=days)


@pytest.fixture
def world(tmp_path, monkeypatch):
    """Forty Korean and fifteen American shares that wander, under indexes that rise and fall at different times."""
    shares = [*(f"KR_{i:02}" for i in range(40)), *(f"US_{i:02}" for i in range(15))]
    home = {"KR": swing(SEOUL, 0.25), "US": swing(NEW_YORK, 0.45)}  # up from February and from May on, down from August and from November on
    moves = np.random.default_rng(5).normal(0.0005, 0.02, (len(DAYS), len(shares)))
    opened = np.column_stack([DAYS.isin(home[share[:2]].index) for share in shares])
    close = 100 * np.exp(np.where(opened, moves, 0.0).cumsum(axis=0))
    fields = {"close": close, "high": close, "report_age": np.full(close.shape, np.nan), "in_index": np.ones(close.shape, bool),
              "home": pd.DataFrame(home).reindex(DAYS).ffill().bfill()[[share[:2] for share in shares]].to_numpy()}
    for module in (study, indices):
        monkeypatch.setattr(module, "load_kospi", lambda: home["KR"])
    monkeypatch.setattr(indices, "load_sp500", lambda: home["US"])
    funds = pd.Series(np.random.default_rng(6).normal(0.0002, 0.003, len(DAYS)), index=DAYS)
    monkeypatch.setattr(track, "parked", lambda days: funds[days].to_numpy())
    monkeypatch.setattr(history, "SIM_START", dt.date(2024, 7, 1))
    for name in ("GOLD_NAV", "GOLD_BACKTEST", "GOLD_IDEAS_LOG"):
        monkeypatch.setattr(lake, name, tmp_path / name)

    def until(day: str) -> tuple[panel.Panel, live.Quotes]:
        quotes = live.Quotes(DAYS, shares, fields, np.ones(close.shape, bool), np.where(opened, close, np.nan), close, np.zeros(close.shape, bool), panel.sessions(DAYS, shares)).until(pd.Timestamp(day))
        p = panel.Panel("POOL", quotes.days, shares, quotes.fields, quotes.member, quotes.opened, quotes.won, quotes.dead, np.ones(len(quotes.days)), {"allweather": funds[quotes.days].to_numpy()}, 200, f"until {day}")
        monkeypatch.setattr(panel, "load", lambda name: p)
        for cached in (study.formulas, study.ends):
            cached.cache_clear()
        return p, quotes
    yield until
    for cached in (study.formulas, study.ends):
        cached.cache_clear()


def evenings(quotes: live.Quotes, after: str, parts: list[dict] = ()) -> list[dict]:
    """The record of every evening in Seoul after a day, each going on from the one before."""
    out = []
    for day in SEOUL[(SEOUL > after) & (SEOUL <= quotes.days[-1])]:
        parts = live.decisions(PLAN, day.date(), quotes, {part["after"]: part for part in parts}, lambda day: "")
        out.append({"as_of": f"{day:%Y-%m-%d}", "decided": {"dual": parts}, "lists": {}})
    return out


def shown(line: pd.Series) -> None:
    lake.GOLD_NAV.write_text(json.dumps(history.page(line, {})), encoding="utf-8")


def test_what_the_evenings_decide_earns_what_the_backtest_says(world):
    p, quotes = world("2025-12-30")
    records = evenings(quotes, f"{p.days[p.first]:%Y-%m-%d}")
    chosen = [set(part["shares"]) for record in records for part in record["decided"]["dual"]]
    kinds = {frozenset(share[:2] for share in shares) for shares in chosen}
    assert kinds == {frozenset(), frozenset({"KR"}), frozenset({"US"}), frozenset({"KR", "US"})}  # every state of the two indexes occurs
    followed, backtest = track.follow(PLAN, records, quotes), pd.Series(study.run(PLAN)["values"], index=p.days[p.first:])
    assert len(followed) > 500 and (followed / backtest[followed.index] * backtest[followed.index[0]]).to_numpy() == pytest.approx(1, rel=1e-9)


def test_the_line_goes_on_where_the_backtest_ends(world):
    p, _ = world("2025-01-31")  # both indexes are down and the parts were made equal at new year
    past = history.backtest(FILE)
    assert past["dates"][:2] == ["2024-06-30", "2024-07-01"] and past["values"][0] == 100 and past["dates"][-1] == "2025-01-31" and past["panel"] == p.id
    assert [(part["after"], part["day"]) for part in past["parts"]] == [(0, "2025-01-31"), (5, "2025-01-08"), (10, "2025-01-15"), (15, "2025-01-22")]
    _, quotes = world("2025-12-30")
    whole = history.backtest(FILE)
    shown(pd.Series([100.0, 101.0], index=pd.to_datetime(["2024-06-30", "2024-07-01"])))  # the line of the rule before this one
    line = history.line(PLAN, past, evenings(quotes, "2025-01-31", past["parts"]), quotes)
    assert [f"{day:%Y-%m-%d}" for day in line.index] == whole["dates"]  # no session is lost, though the first evening comes later
    assert line.to_numpy() == pytest.approx(whole["values"], abs=0.03) and max(whole["values"][-200:]) > 1.1 * min(whole["values"][-200:])


def test_the_shares_held_at_the_end_are_the_engines(world):
    p, _ = world("2025-06-30")
    parts = history.standing(PLAN, p)
    places = [len(part["shares"]) for part in parts]
    assert min(places) > 0 and study.run(PLAN)["exposure"][-1] == pytest.approx(PLAN.size * sum(places) / 4, abs=0.02)
    memory = live.decisions(PLAN, dt.date(2025, 6, 30), live.Quotes(p.days, p.shares, p.fields, p.member, p.trade_open, p.trade_close, p.dead, panel.sessions(p.days, p.shares)), {}, lambda day: "")
    assert [part["day"] for part in memory] == [part["day"] for part in parts] and [set(part["shares"]) for part in memory] != [set(part["shares"]) for part in parts]  # a share that was held stays longer


def test_a_session_once_shown_keeps_its_value(world):
    world("2025-01-31")
    past = history.backtest(FILE)
    shown(pd.Series(past["values"], index=pd.to_datetime(past["dates"])))
    _, quotes = world("2025-06-30")
    records = evenings(quotes, "2025-01-31", past["parts"])
    first = history.line(PLAN, past, records, quotes)
    shown(first)
    _, later = world("2025-07-01")
    records += evenings(later, "2025-06-30", records[-1]["decided"]["dual"])
    later.won[later.days >= "2025-06-02"] *= 1.1  # prices corrected afterwards
    later.won[np.ix_(later.days >= "2025-06-30", np.arange(40, 55))] *= 1.05  # and New York's close, which had not been in on the last evening
    second = history.line(PLAN, past, records, later)
    assert second[:"2025-06-29"].equals(first[:"2025-06-29"]) and len(second) == len(first) + 1
    assert 1.005 < second["2025-06-30"] / first["2025-06-30"] < 1.05  # the last session is set again, by the move of that day alone
    shown(second)
    assert history.line(PLAN, past, records, later).equals(second)  # the same evening again


def test_a_new_backtest_is_refused_once_the_rule_has_been_followed(world, capsys):
    world("2025-01-31")
    lake.GOLD_IDEAS_LOG.mkdir()
    (lake.GOLD_IDEAS_LOG / "2025-01-30.json").write_text(json.dumps({"as_of": "2025-01-30", "decided": {"steady": []}, "lists": {}}), encoding="utf-8")
    assert history.main() == 0 and history.past()["made"] == FILE.doc["made"]
    lake.GOLD_BACKTEST.unlink()
    (lake.GOLD_IDEAS_LOG / "2025-01-31.json").write_text(json.dumps({"as_of": "2025-01-31", "decided": {"dual": []}, "lists": {}}), encoding="utf-8")
    assert history.main() == 1 and not lake.GOLD_BACKTEST.exists() and "goes on" in capsys.readouterr().out


def test_what_was_followed_stands_beside_the_two_indexes():
    line = pd.Series([100.0, 102.0, 104.0, 103.0], index=pd.to_datetime(["2026-12-24", "2026-12-28", "2026-12-29", "2026-12-30"]))
    others = {"KOSPI": line * 2, "SP500": pd.Series(50.0, index=line.index), "NASDAQ100": line}
    old = {"as_of": "2026-12-24", "decided": {"steady": []}, "lists": {}}
    first = {"as_of": "2026-12-28", "decided": {"dual": [{"after": 0, "day": "2026-11-30", "shares": []}]}, "lists": {}}
    assert track.beside(line, others, [old]) is None and track.beside(line[:"2026-12-28"], others, [old, first]) is None
    assert track.beside(line, others, [old, first]) == {"since": "2026-12-28", "dates": ["2026-12-29", "2026-12-30"], "rule": [1.96, 0.98], "kospi": [1.96, 0.98], "sp500": [0, 0]}


@pytest.fixture
def known(tmp_path, monkeypatch):
    days = pd.bdate_range("2019-01-01", "2020-12-31")
    monkeypatch.setattr(lake, "GOLD_BENCHMARKS", tmp_path / "benchmarks.csv")
    dollar = pd.Series(1000.0, index=days)
    dollar["2020-06-01":] = 2000.0
    monkeypatch.setattr(history, "load_usdkrw", lambda: dollar)
    monkeypatch.setattr(history, "load_kospi_total_return", lambda: pd.Series(np.arange(len(days)) + 1.0, index=days))
    return days


def test_every_line_starts_at_100_the_day_before(known):
    pd.DataFrame({"NASDAQ100": np.arange(len(known)) + 1.0, "KOSPI200": 5.0}, index=known).to_csv(lake.GOLD_BENCHMARKS)
    line = pd.Series(np.linspace(100, 150, 262), index=pd.bdate_range("2020-01-01", periods=262))
    others = history.rivals(line.index)
    assert list(others) == ["KOSPI", "NASDAQ100", "KOSPI200"] and others["KOSPI200"].eq(100).all()
    assert others["NASDAQ100"].iloc[-1] == pytest.approx(2 * others["KOSPI"].iloc[-1])  # in won, whose dollar doubled
    page = build_nav(history.page(line, others))
    assert page["dates"][0] == "2020-01-01" and {line["values"][0] for line in page["lines"]} == {100} and page["as_of"] == "2020-12-31"
    assert [line["name"] for line in page["lines"]] == ["듀얼 모멘텀", "코스피", "나스닥 100", "코스피 200"]
    said = history.evidence(line, others["KOSPI"], "2026-12-25")
    assert said["made"] == "2026-12-25" and said["low"] < study.measure(line.to_numpy()[1:] / 100, others["KOSPI"].to_numpy()[1:] / 100, line.index[1:])["gap"]


def test_a_line_without_a_price_is_an_error_not_a_gap(known):
    pd.DataFrame({"SP500": 1.0}, index=known[-10:]).to_csv(lake.GOLD_BENCHMARKS)
    with pytest.raises(RuntimeError, match="SP500"):
        history.rivals(known[known >= "2020-01-01"])


def test_the_funds_the_line_needs_are_priced():
    assert {("US", ticker) for ticker in allweather.WEIGHTS} <= FUNDS
