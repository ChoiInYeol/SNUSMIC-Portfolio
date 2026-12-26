"""verdict/factory/history.py and track.py: the backtest up to the first published evening, then what was decided."""

import datetime as dt
import json

import numpy as np
import pandas as pd
import pytest

from verdict import lake
from verdict.backtest import allweather
from verdict.factory import history, live, panel, study, track
from verdict.factory.followed import DUAL, TOP3
from verdict.portfolio.idea_record import decided, standing
from verdict.portfolio.universe import FUNDS
from verdict.prices import indices
from verdict.prices.calendars import is_trading_day
from verdict.site.strategy import build_nav

PLAN = DUAL.plan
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
    fields = {**{name: close for name in ("open", "high", "low", "close")}, **{name: np.ones(close.shape) for name in ("volume", "value")},
              "report_age": np.full(close.shape, np.nan), "in_index": np.ones(close.shape, bool),
              "home": pd.DataFrame(home).reindex(DAYS).ffill().bfill()[[share[:2] for share in shares]].to_numpy()}
    for module in (study, indices):
        monkeypatch.setattr(module, "load_kospi", lambda: home["KR"])
    monkeypatch.setattr(indices, "load_sp500", lambda: home["US"])
    funds = pd.Series(np.random.default_rng(6).normal(0.0002, 0.003, len(DAYS)), index=DAYS)
    monkeypatch.setattr(track, "outside", lambda plan, days: funds[days].to_numpy() if plan.parked == "allweather" else np.zeros(len(days)))
    monkeypatch.setattr(history, "SIM_START", dt.date(2024, 7, 1))
    monkeypatch.setattr(history, "BEGIN", pd.Timestamp("2024-06-30"))
    for name in ("GOLD_NAV", "GOLD_BACKTEST", "GOLD_IDEAS_LOG"):
        monkeypatch.setattr(lake, name, tmp_path / name)

    def until(day: str) -> tuple[panel.Panel, live.Quotes]:
        quotes = live.Quotes(DAYS, shares, fields, np.ones(close.shape, bool), np.where(opened, close, np.nan), close, np.zeros(close.shape, bool), panel.sessions(DAYS, shares)).until(pd.Timestamp(day))
        p = panel.Panel("POOL", quotes.days, shares, quotes.fields, quotes.member, quotes.opened, quotes.won, quotes.dead, np.ones(len(quotes.days)),
                        {"allweather": funds[quotes.days].to_numpy(), "cash": np.zeros(len(quotes.days))}, 200, f"until {day}")
        monkeypatch.setattr(panel, "load", lambda name, real=panel.load: p if name == "POOL" else panel._american())
        for cached in (study.formulas, study.ends):
            cached.cache_clear()
        return p, quotes
    yield until
    for cached in (study.formulas, study.ends):
        cached.cache_clear()


def evenings(quotes: live.Quotes, after: str, parts: list[dict] = (), one=DUAL) -> list[dict]:
    """The record of every evening after a day, each going on from the one before."""
    out, quotes = [], quotes.only(one.markets)
    days = SEOUL if one == DUAL else NEW_YORK
    for day in days[(days > after) & (days <= quotes.days[-1])]:
        parts = live.decisions(one.plan, day.date(), quotes, {part["after"]: part for part in parts}, lambda day: "")
        out.append({"as_of": f"{day:%Y-%m-%d}", "parts": {part["after"]: part for part in parts}, "shares": []})
    return out


def shown(line: pd.Series, key: str = "dual") -> None:
    lake.GOLD_NAV.write_text(json.dumps(history.page({key: line}, {})), encoding="utf-8")


def test_what_the_evenings_decide_earns_what_the_backtest_says(world):
    p, quotes = world("2025-12-30")
    records = evenings(quotes, f"{p.days[p.first]:%Y-%m-%d}")
    chosen = [set(part["shares"]) for record in records for part in record["parts"].values()]
    kinds = {frozenset(share[:2] for share in shares) for shares in chosen}
    assert kinds == {frozenset(), frozenset({"KR"}), frozenset({"US"}), frozenset({"KR", "US"})}  # every state of the two indexes occurs
    followed, backtest = track.follow(DUAL, records, quotes), pd.Series(study.run(PLAN)["values"], index=p.days[p.first:])
    assert len(followed) > 500 and (followed / backtest[followed.index] * backtest[followed.index[0]]).to_numpy() == pytest.approx(1, rel=1e-9)


def test_the_weeks_of_three_shares_earn_what_their_backtest_says(world):
    """Equal parts again only in a week that changes the list: told by the evenings, and by the engine on New York's days alone."""
    _, quotes = world("2025-12-30")
    begun = decided(history.choices(TOP3), "2024-03-28")  # a year of prices is there from January on
    records = evenings(quotes, "2024-03-28", list(begun.values()), one=TOP3)
    lists = [record["parts"][0]["shares"] for record in records]
    changed, weeks = sum(set(a) != set(b) for a, b in zip(lists, lists[1:])), len({record["parts"][0]["day"] for record in records})
    assert {len(shares) for shares in lists} == {3} and 5 < changed < weeks - 5 and all(share.startswith("US_") for shares in lists for share in shares)
    followed, p = track.follow(TOP3, [{"as_of": "2024-03-28", "parts": begun}, *records], quotes), panel.load("US")
    backtest = pd.Series(study.run(TOP3.plan)["values"], index=p.days[p.first:])
    first = pd.Timestamp(next(record["as_of"] for record, own in zip(records, lists) if set(own) != set(lists[0]))) + pd.Timedelta(days=7)  # equal parts again: both hold the same from here on
    ratio = (followed / backtest).dropna()[first:]
    assert len(ratio) > 300 and ratio.to_numpy() == pytest.approx(ratio.iloc[-1], rel=5e-6)  # but for a remainder of cash from before


def test_a_line_of_a_few_shares_is_told_on_public_prices(world, monkeypatch):
    """What three shares were worth day by day would give away the private prices they were chosen on."""
    p, quotes = world("2025-01-31")
    asked = []

    def public(shares, end):
        asked.append((shares, end))
        return live.replace(quotes, won=quotes.won * 7, opened=quotes.opened * 7)
    monkeypatch.setattr(history, "_on_yahoo", public)
    past = history.backtest(TOP3)
    assert len(asked) == 1 and asked[0][1] == p.days[-1] and len(asked[0][0]) >= 3 and past["values"][0] == 100 and past["values"][-1] != 100
    assert history.backtest(DUAL)["values"][-1] and len(asked) == 1  # dozens of shares tell nothing about one


def test_three_shares_keep_their_weights_where_the_backtest_ends(world, monkeypatch):
    """They are made equal only when the list changes, so the line goes on from the last change and not from equal parts at its end."""
    monkeypatch.setattr(history, "_on_yahoo", lambda shares, end: world(f"{end:%Y-%m-%d}")[1])
    world("2025-02-07")
    past = history.backtest(TOP3)
    part = past["parts"][-1]
    weeks = [record["parts"][0] for record in evenings(world("2025-02-07")[1], part["day"], [part], one=TOP3)]
    assert part["day"] < "2025-02-01" and weeks[-1]["day"] == "2025-02-07" and set(weeks[-1]["shares"]) == set(part["shares"])  # looked at again since, with the same answer
    _, quotes = world("2025-06-30")
    whole = history.backtest(TOP3)
    shown(pd.Series(past["values"], index=pd.to_datetime(past["dates"])), "top3")
    line = history.line(TOP3, past, evenings(quotes, "2025-02-07", weeks[-1:], one=TOP3), quotes)
    assert line.to_numpy() == pytest.approx(whole["values"], rel=3e-4) and len(line) == len(whole["dates"])


def test_the_line_goes_on_where_the_backtest_ends(world):
    p, _ = world("2025-01-31")  # both indexes are down and the parts were made equal at new year
    past = history.backtest(DUAL)
    assert past["dates"][:2] == ["2024-06-30", "2024-07-01"] and past["values"][0] == 100 and past["dates"][-1] == "2025-01-31" and past["panel"] == p.id
    stands = decided(history.decisions(past))
    assert {after: part["day"] for after, part in stands.items()} == {0: "2025-01-31", 5: "2025-01-08", 10: "2025-01-15", 15: "2025-01-22"}
    _, quotes = world("2025-12-30")
    whole = history.backtest(DUAL)
    shown(pd.Series([100.0, 101.0], index=pd.to_datetime(["2024-06-30", "2024-07-01"])))  # the line of the rule before this one
    line = history.line(DUAL, past, evenings(quotes, "2025-01-31", [*stands.values()]), quotes)
    assert [f"{day:%Y-%m-%d}" for day in line.index] == whole["dates"]  # no session is lost, though the first evening comes later
    assert line.to_numpy() == pytest.approx(whole["values"], abs=0.03) and max(whole["values"][-200:]) > 1.1 * min(whole["values"][-200:])


def test_the_decisions_kept_tell_when_each_share_of_the_last_year_was_bought(world, monkeypatch):
    """A share's return counts from its own purchase, however long before."""
    monkeypatch.setattr(history, "TOLD", pd.DateOffset(months=6))
    world("2025-12-30")

    def held(records) -> set[tuple]:
        """Every share with the closes that asked for it and gave it up again."""
        since, out = {}, set()
        for record, now in standing(DUAL, records):
            out |= {(share, since.pop(share), record["as_of"]) for share in since.keys() - now}
            since |= {share: record["as_of"] for share in now - since.keys()}
        return {(share, day, end) for share, day, end in out | {(share, day, "9999") for share, day in since.items()} if end > "2025-06-30"}
    everything, kept = history.choices(DUAL), history.decisions(history.backtest(DUAL))
    assert held(kept) == held(everything) and len(kept) < len(everything) - 10 and {"", "KR", "US"} == {share[:2] for share, *_ in held(kept)}
    assert min(day for _, day, _ in held(kept)) == max(part["day"] for part in history.backtest(DUAL)["parts"][:4])  # no further back than the oldest needs
    assert held(kept[8:]) != held(everything)


def test_the_shares_held_at_the_end_are_the_engines(world):
    p, _ = world("2025-06-30")
    parts = [part for _, part in sorted(decided(history.choices(DUAL), "2025-06-30").items())]
    places = [len(part["shares"]) for part in parts]
    assert min(places) > 0 and study.run(PLAN)["exposure"][-1] == pytest.approx(PLAN.size * sum(places) / 4, abs=0.02)
    memory = live.decisions(PLAN, dt.date(2025, 6, 30), live.Quotes(p.days, p.shares, p.fields, p.member, p.trade_open, p.trade_close, p.dead, panel.sessions(p.days, p.shares)), {}, lambda day: "")
    assert [part["day"] for part in memory] == [part["day"] for part in parts] and [set(part["shares"]) for part in memory] != [set(part["shares"]) for part in parts]  # a share that was held stays longer


def test_a_session_once_shown_keeps_its_value(world):
    world("2025-01-31")
    past = history.backtest(DUAL)
    shown(pd.Series(past["values"], index=pd.to_datetime(past["dates"])))
    _, quotes = world("2025-06-30")
    records = evenings(quotes, "2025-01-31", past["parts"])
    first = history.line(DUAL, past, records, quotes)
    shown(first)
    _, later = world("2025-07-01")
    records += evenings(later, "2025-06-30", list(records[-1]["parts"].values()))
    later.won[later.days >= "2025-06-02"] *= 1.1  # prices corrected afterwards
    later.won[np.ix_(later.days >= "2025-06-30", np.arange(40, 55))] *= 1.05  # and New York's close, which had not been in on the last evening
    second = history.line(DUAL, past, records, later)
    assert second[:"2025-06-29"].equals(first[:"2025-06-29"]) and len(second) == len(first) + 1
    assert 1.005 < second["2025-06-30"] / first["2025-06-30"] < 1.05  # the last session is set again, by the move of that day alone
    shown(second)
    assert history.line(DUAL, past, records, later).equals(second)  # the same evening again


def test_a_backtest_that_changes_the_line_is_refused_once_the_rule_has_been_followed(world, capsys):
    world("2025-01-31")
    lake.GOLD_IDEAS_LOG.mkdir()
    TOP3.log.mkdir()
    old = {"as_of": "2025-01-30", "recorded_at": "2025-01-30T09:40:00+00:00", "decided": {"steady": []}, "lists": {}}
    (lake.GOLD_IDEAS_LOG / "2025-01-30.json").write_text(json.dumps(old), encoding="utf-8")
    (TOP3.log / "2025-01-30.json").write_text(json.dumps({**old, "decided": {"top3": []}, "lists": {"top3": []}}), encoding="utf-8")
    assert history.main(["dual"]) == 0 and history.past(DUAL)["made"] == DUAL.spec.doc["made"]
    (lake.GOLD_IDEAS_LOG / "2025-01-31.json").write_text(json.dumps({**old, "as_of": "2025-01-31", "decided": {"dual": []}, "lists": {"dual": []}}), encoding="utf-8")
    kept = history.past(DUAL)
    lake.GOLD_BACKTEST.write_text(json.dumps({**kept, "parts": []}), encoding="utf-8")
    assert history.main(["dual"]) == 0 and history.past(DUAL) == kept  # the decisions behind the same line may be written anew
    world("2025-02-07")
    assert history.main(["dual"]) == 1 and history.past(DUAL) == kept and "goes on" in capsys.readouterr().out


def test_what_was_followed_stands_beside_its_two_indexes():
    line = pd.Series([100.0, 102.0, 104.0, 103.0], index=pd.to_datetime(["2026-12-24", "2026-12-28", "2026-12-29", "2026-12-30"]))
    others = {"KOSPI": line * 2, "SP500": pd.Series(50.0, index=line.index), "NASDAQ100": line}
    assert track.beside(line["2026-12-28":"2026-12-28"], others, DUAL.against) is None  # its first evening
    assert track.beside(line["2026-12-28":], others, DUAL.against) == {
        "since": "2026-12-28", "dates": ["2026-12-29", "2026-12-30"], "values": [1.96, 0.98], "indexes": [{"key": "KOSPI", "values": [1.96, 0.98]}, {"key": "SP500", "values": [0, 0]}]}


def test_what_was_told_after_an_open_is_bought_at_the_next_one(world):
    """The account of what was published starts outside shares, and never buys at an open that had passed when its decision was told."""
    _, quotes = world("2025-06-30")
    share, days = "US_00", quotes.days
    friday, monday, tuesday = (pd.Timestamp(day) for day in ("2025-06-13", "2025-06-16", "2025-06-17"))

    def earned(told, day="2025-06-13"):
        record = {"as_of": day, "recorded_at": told, "parts": {0: {"after": 0, "day": day, "shares": [share]}}, "shares": []}
        return track.follow(TOP3, [record], quotes)
    tonight = earned("2025-06-30T18:40:00+09:00", "2025-06-30")
    assert list(tonight) == [1] and tonight.index[0] == days[-1] and track.beside(tonight, {}, TOP3.against) is None  # its first evening
    on_time, late = earned("2025-06-16T18:40:00+09:00"), earned("2025-06-16T22:31:00+09:00")  # New York opens at 22:30 in summer
    price = pd.Series(quotes.won[:, quotes.shares.index(share)], index=days)
    assert (on_time.index[0], late.index[0]) == (friday, monday) and on_time[friday] == late[monday] == 1
    assert on_time[tuesday] / on_time[monday] - 1 == pytest.approx((price[tuesday] / price[monday] - 1) / 3, abs=2e-3) and on_time[monday] != 1
    assert late[tuesday] < 1 and late[tuesday] == pytest.approx(1, abs=2e-3)  # the costs of that day's open alone


def test_new_money_is_in_nothing_until_the_first_open(world):
    """The account of what was published is in the funds on its first evening. A reader who begins is not: what they do until that open is not theirs."""
    _, quotes = world("2025-06-30")
    out = [{"as_of": "2025-06-13", "recorded_at": "2025-06-13T18:40:00+09:00", "parts": {after: {"after": after, "day": "2025-06-13", "shares": []} for after in DUAL.plan.after}, "shares": []}]
    kept, new = track.follow(DUAL, out, quotes), track.follow(DUAL, out, quotes, new=True)
    assert new.iloc[:2].tolist() == [1, 1] != kept.iloc[:2].tolist() and (kept / new).iloc[1:].to_numpy() == pytest.approx(kept.iloc[1])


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
    page = build_nav(history.page({"top3": line * 1.0, "dual": line}, others))
    assert page["dates"][0] == "2020-01-01" and {line["values"][0] for line in page["lines"]} == {100} and page["as_of"] == "2020-12-31"
    assert [line["name"] for line in page["lines"]] == ["미국 상승률 상위 3종목", "듀얼 모멘텀", "코스피", "나스닥 100", "코스피 200"]
    with pytest.raises(RuntimeError, match="dual"):
        history.page({"top3": line, "dual": line[:-1]}, others)
    said = history.evidence(line, others["KOSPI"], "2026-12-25")
    assert said["made"] == "2026-12-25" and said["low"] < study.measure(line.to_numpy()[1:] / 100, others["KOSPI"].to_numpy()[1:] / 100, line.index[1:])["gap"]


def test_a_line_without_a_price_is_an_error_not_a_gap(known):
    pd.DataFrame({"SP500": 1.0}, index=known[-10:]).to_csv(lake.GOLD_BENCHMARKS)
    with pytest.raises(RuntimeError, match="SP500"):
        history.rivals(known[known >= "2020-01-01"])


def test_the_funds_the_line_needs_are_priced():
    assert {("US", ticker) for ticker in allweather.WEIGHTS} <= FUNDS
