"""verdict/portfolio/ideas.py: what each strategy holds or would buy on today's prices."""

import datetime as dt
import json
import sqlite3
from contextlib import closing

import numpy as np
import pandas as pd
import pytest

from verdict import lake
from verdict.factory import live, panel, spec
from verdict.factory.followed import DUAL, TOP3
from verdict.market import members, naver
from verdict.portfolio import idea_record, ideas, universe
from verdict.prices import indices

TODAY = dt.date(2026, 12, 21)
PLAN = DUAL.plan


def seoul(when: str) -> dt.datetime:
    return dt.datetime.fromisoformat(f"{when}+09:00")


def bars(last: float, end: str = "2026-12-21") -> pd.DataFrame:
    """A steady climb from 100 to `last` over 300 sessions."""
    close = pd.Series(np.linspace(100, last, 300), index=pd.bdate_range(end=end, periods=300))
    return pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1.0})


def quotes(rise: dict[str, float], home: dict[str, float] | None = None, end: dt.date = TODAY) -> live.Quotes:
    """Shares that climb in a straight line over 300 days, `rise` times their first price in all, under indexes that do the same."""
    steps, home = np.arange(300)[:, None] / 300, {"KR": 1.0, "US": 1.0} | (home or {})
    close = 100 * (1 + np.array(list(rise.values())) * steps)
    shape = close.shape
    fields = {"close": close, "high": close, "volume": np.ones(shape), "report_age": np.full(shape, np.nan), "in_index": np.ones(shape, bool),
              "home": 100 * (1 + np.array([home[share[:2]] for share in rise]) * steps)}
    return live.Quotes(pd.bdate_range(end=end, periods=300), list(rise), fields, np.ones(shape, bool), close, close, np.zeros(shape, bool), [])


def test_a_share_without_a_price_stands_at_its_last_one_or_is_left_out(monkeypatch, capsys):
    prices = {"FAST": bars(400), "SLOW": bars(200), "HALTED": bars(200).iloc[40:].drop(bars(200).index[60:70])}
    monkeypatch.setattr(ideas, "quote", lambda market, ticker, today: prices.get(ticker))
    ranks = {"stocks": [{"market": "US", "ticker": "SLOW", "rs": 71.4}], "as_of": {"US": "2026-12-21"}}
    known = ideas.Known({"US_FAST": {"name": "빠른", "reason": "S&P 500"}}, ranks, {"US": np.linspace(-20, 20, 100)}, 1300.0, set(), "", {"US_STILL": ("2026-12-18", 12.5), "US_GONE": ("2026-12-18", 9.0)})

    def found(weights, ahead=("US_OTHER", "US_FAST")):
        return ideas.shares(weights, ahead, {"US_OTHER": 2.5, "US_FAST": 1.23456}, known, TODAY)
    rows = found({"US_FAST": 0.05, "US_GONE": 0.05, "US_SLOW": 0.025})
    assert [(row["ticker"], row["name"], row["weight_pct"], row["rs"]) for row in rows] == [("FAST", "빠른", 5, 99), ("SLOW", "SLOW", 2.5, 71)]  # a rank already published for this close is kept
    assert [(row["rank"], row["gain_pct"]) for row in rows] == [(2, 123.5), (None, None)]  # the second does not meet the conditions any more
    assert rows[0]["price"] == 400 and rows[0]["traded_krw"] == 1_000_000 and "US_GONE has no recent price and is left out" in capsys.readouterr().out
    assert [(row["rank"], row["gain_pct"]) for row in found({"US_FAST": 0.05}, ())] == [(None, None)]  # too few are priced to say how they rank
    # Whoever holds a share whose price did not come has to know that it still belongs to the list.
    known.ranks["stocks"].append({"market": "US", "ticker": "STILL", "rs": 88.0})
    (still,) = found({"US_STILL": 0.05})
    assert (still["price"], still["quote_date"], still["rs"], still["traded_krw"]) == (12.5, "2026-12-18", 88, None) and "US_STILL" in capsys.readouterr().out
    # Halted for ten of its first 260 sessions, it can be chosen: the rule fills them. The site takes a row without an RS for a fund.
    assert len(prices["HALTED"]) == 250 and found({"US_HALTED": 0.05})[0]["rs"] is not None


def test_a_share_that_stopped_trading_has_no_price(tmp_path, monkeypatch):
    monkeypatch.setattr(lake, "SILVER_PRICES", tmp_path)
    for name, end in (("NOW", "2026-12-18"), ("HALTED", "2026-11-02")):
        bars(200, end).to_csv(tmp_path / f"US_{name}.csv", index_label="date")
    assert ideas.quote("US", "NOW", TODAY) is not None and ideas.quote("US", "HALTED", TODAY) is None and ideas.quote("US", "NEVER", TODAY) is None


def test_each_part_is_decided_once_on_its_own_day(monkeypatch, capsys):
    asked = []

    def decide(plan, quotes, held=frozenset()):
        asked.append((quotes, set(held)))
        return live.Decision(("KR_2",), ("KR_2", "KR_3"), ("KR_2", "KR_3", "US_4"), {"KR": 3.014, "US": -1.0}, {})
    monkeypatch.setattr(live, "decide", decide)
    quotes = type("Q", (), {"until": lambda self, day: day.isoformat()})()
    # The rule before this one held a share. Its decision has no day here, so every part is decided anew, and may keep the share.
    before = {0: {"after": 0, "day": "", "shares": ["KR_1"]}}
    parts = live.decisions(PLAN, dt.date(2026, 12, 24), quotes, before, lambda day: "")
    assert [(p["after"], p["day"]) for p in parts] == [(0, "2026-11-30"), (5, "2026-12-07"), (10, "2026-12-14"), (15, "2026-12-21")]
    assert asked[0] == ("2026-11-30", {"KR_1"}) and parts[0] == {"after": 0, "day": "2026-11-30", "gap": {"KR": 3.01, "US": -1.0}, "shares": ["KR_2"], "ranked": ["KR_2", "KR_3"]}
    before = {p["after"]: p for p in parts}
    asked.clear()
    late = live.decisions(PLAN, dt.date(2026, 12, 30), quotes, before, lambda day: "no prices")
    assert late == parts and not asked and "no prices" in capsys.readouterr().out  # what was decided before stands
    again = live.decisions(PLAN, dt.date(2026, 12, 30), quotes, before, lambda day: "")
    assert asked == [("2026-12-30", {"KR_2"})] and again[1:] == parts[1:]
    assert idea_record.decided([{"as_of": "2026-12-30", "parts": {part["after"]: part for part in again}}], "2026-12-29") == {}


def test_a_week_is_decided_on_new_yorks_last_close_of_it(monkeypatch):
    monkeypatch.setattr(live, "decide", lambda plan, quotes, held=frozenset(): live.Decision(("US_1",), ("US_1", "US_2"), ("US_1", "US_2"), {}, {}))
    quotes = type("Q", (), {"until": lambda self, day: day.isoformat()})()
    (part,) = live.decisions(TOP3.plan, dt.date(2026, 12, 24), quotes, {}, lambda day: "")  # Christmas is a Friday
    assert part == {"after": 0, "day": "2026-12-24", "shares": ["US_1"], "ranked": ["US_1", "US_2"]}  # it asks no index, so it records no gap
    assert live.period_end(TOP3.plan, dt.date(2026, 12, 24)) == dt.date(2026, 12, 31) and live.decisions(TOP3.plan, dt.date(2026, 12, 30), quotes, {0: part}, lambda day: "") == [part]


def test_nothing_is_decided_from_a_part_of_the_pool(monkeypatch):
    monkeypatch.setattr(ideas, "closed_bar_end", lambda market, day: min(day, dt.date(2026, 12, 30 if market == "KR" else 29)))  # the evening of the 30th
    day, now = dt.date(2026, 12, 30), quotes({"KR_1": 1.0, "KR_2": 1.0, "US_1": 1.0}, end=dt.date(2026, 12, 30))
    now.fields["volume"][-1, 2] = 0  # New York has not traded on the 30th yet
    levels, pool = {market: pd.Series(1.0, index=now.days) for market in ideas.HOME}, {"KR_1", "KR_2", "US_1"}

    def missing(loaded="2026-12-29", pool=pool, levels=levels):
        return ideas.lacking(day, ideas.priced(now, pool, levels), loaded)
    # It loads before New York closes, so on most evenings it is a session behind; two are too many.
    assert missing() == missing("2026-12-28") == "" and "is not there" in missing("") and "ends on 2026-12-24" in missing("2026-12-24")
    assert "50%" in missing(pool=pool | {"US_NEVER"}) and "KOSPI" in missing(levels=levels | {"KR": levels["KR"][:-1]})
    assert missing(levels={"US": levels["US"]}, pool={"US_1"}) == ""  # a rule of American shares waits for New York alone
    assert ideas.lacking(day, ideas.priced(now, set(), levels))  # nothing is waiting either while nobody knows the members


def logged(day: str, *parts: dict, shares: list[dict] = (), at: str | None = None) -> dict:
    """An evening as idea_record.logs tells it."""
    return {"as_of": day, "recorded_at": seoul(at or f"{day}T18:40").isoformat(), "parts": {part["after"]: part for part in parts}, "shares": list(shares)}


@pytest.fixture
def evening(tmp_path, monkeypatch):
    """The files and prices build() reads on December 30: every share has a price but for the cheap gold fund."""
    ranks = {"stocks": [{"market": "KR", "ticker": "1", "name": "가", "rs": 90}], "unranked": [], "as_of": {"KR": "2026-12-29", "US": "2026-12-29"}}
    pd.DataFrame([{"rating_class": "buy", "report_date": "2026-09-08", "market": "KR", "ticker": t, "school": "star", "display_name": n} for t, n in (("1", "가나"), ("2", "나"))]).to_csv(tmp_path / "reports.csv")
    monkeypatch.setattr(lake, "GOLD_REPORT_PERFORMANCE", tmp_path / "reports.csv")
    monkeypatch.setattr(lake, "GOLD_IDEAS_LOG", tmp_path / "ideas")
    monkeypatch.setattr(ideas, "quote", lambda market, ticker, today: None if ticker == "GLDM" else bars(1.0, "2026-12-30"))
    now = quotes({"KR_1": 3.0, "KR_2": 1.0, "US_4": 2.0}, {"US": -0.5}, end=dt.date(2026, 12, 30))
    monkeypatch.setattr(ideas, "HOME", {market: (index, lambda: pd.Series(1.0, index=now.days)) for market, (index, _) in ideas.HOME.items()})
    monkeypatch.setattr(ideas, "closed_bar_end", lambda market, day: day)
    monkeypatch.setattr(ideas, "listed_names", lambda: {"US_4": "라"})
    monkeypatch.setattr(members, "known", lambda: True)
    monkeypatch.setattr(members, "on", lambda day: {"SP500": {"US_4"}, "NASDAQ100": {"US_4"}, "KOSPI200": {"KR_1"}, "KOSDAQ150": set()})

    def known(records=(), **changes) -> ideas.Known:
        facts = {"ranks": ranks, "strengths": {market: np.arange(99) for market in ("KR", "US")}, "dollar": 1400.0, "pool": {"KR_1", "US_4"}, "loaded": "2026-12-30", "recorded": {}} | changes
        return ideas.Known(names=ideas.described(dt.date(2026, 12, 30), list(records), ranks), **facts)
    return now, known


def test_the_list_is_the_sum_of_its_parts(evening):
    now, known = evening
    earlier = [{"after": a, "day": d, "shares": s} for a, d, s in ((0, "2026-11-30", []), (5, "2026-12-07", ["KR_1"]), (10, "2026-12-14", []), (15, "2026-12-21", []))]
    records = [logged("2026-12-28", *earlier)]
    out, parts = ideas.build(DUAL, records, now, known(), seoul("2026-12-30T18:35"))
    assert parts[0]["day"] == "2026-12-30" and parts[0]["shares"] == ["KR_1", "KR_2"] and parts[1:] == earlier[1:]  # the S&P 500 is below its average
    weights = {i["ticker"]: i["weight_pct"] for i in out["items"]}
    assert PLAN.size == 0.05 and (weights["1"], weights["2"]) == (2.5, 1.25) and sum(weights.values()) == pytest.approx(100, abs=0.05)
    assert "SPYM" in weights and "SPY" not in weights and "GLD" in weights  # the cheaper share where it has a price
    # The funds are sold in New York tonight. Seoul has closed for the year and opens again on Monday.
    funds, shares = {"market": "US", "day": "2026-12-30", "lines": ["올웨더를 98.75%에서 96.25%로 줄입니다."], "sell": [], "buy": []}, {"market": "KR", "day": "2027-01-04", "lines": ["새로 살 종목: 나", "늘릴 종목: 가"], "sell": [], "buy": ["2"]}
    assert out["trades"] == [funds, shares] and out["told"] == "2026-12-30" and out["news"] is None
    assert [(m["index"], m["up"], m["gap"]) for m in out["trend"]["markets"]] == [("KOSPI", True, 9.0), ("SP500", False, -14.1)] and out["trend"]["average"] == 100
    assert out["next"] == "2027-01-08" and [p["stocks_pct"] for p in out["trend"]["parts"]] == [10, 5, 0, 0]
    assert [(i["ticker"], i["name"], i["reason"], i["rank"]) for i in out["waiting"]] == [("4", "라", "S&P 500, 나스닥 100", 2)]  # bought once its index is up
    assert [i["reason"] for i in out["items"][:2]] == ["코스피 200, 성균관대 STAR 매수 리포트 2026.09.08", "성균관대 STAR 매수 리포트 2026.09.08"]
    assert [i["rank"] for i in out["items"][:3]] == [1, 3, None]  # the last is a fund
    # Each market keeps what it has to trade until the session is over that it is meant for, whatever the other one does.
    records.append(logged("2026-12-30", *parts))
    left = {when: ideas.build(DUAL, records, now, known(), seoul(when))[0] for when in ("2026-12-31T05:59", "2026-12-31T06:00", "2027-01-01T18:35", "2027-01-04T15:29", "2027-01-04T15:30")}
    assert [out["trades"] for out in left.values()] == [[funds, shares], [shares], [shares], [shares], []] and {out["told"] for out in left.values()} == {"2026-12-30"}


def test_the_first_evening_says_that_the_rule_changed(evening):
    now, known = evening
    lake.GOLD_IDEAS_LOG.mkdir()
    old = {"as_of": "2026-12-24", "recorded_at": "2026-12-24T09:40:00+00:00", "decided": {"steady": [{"after": a, "day": "2026-12-07", "shares": ["KR_9"] if a else []} for a in PLAN.after]}, "lists": {"steady": []}}
    (lake.GOLD_IDEAS_LOG / "2026-12-24.json").write_text(json.dumps(old), encoding="utf-8")
    out, parts = ideas.build(DUAL, idea_record.logs(DUAL), now, known(), seoul("2026-12-30T18:35"))
    assert out["news"].startswith("전략이 '리포트 듀얼 모멘텀'에서 '듀얼 모멘텀'으로 바뀌었습니다.") and out["news"].endswith("보유합니다.")
    assert [(trade["market"], trade["lines"]) for trade in out["trades"]] == [("US", ["올웨더를 96.25%에서 90%로 줄입니다."]), ("KR", ["팔 종목: 9", "새로 살 종목: 가, 나"])]
    first = [logged("2026-12-29", *parts)]
    tuesday, wednesday, thursday = (ideas.build(DUAL, first, now, known(), seoul(when))[0] for when in ("2026-12-29T18:45", "2026-12-30T18:35", "2026-12-31T18:35"))
    assert tuesday["news"] == out["news"] and wednesday["trades"] == thursday["trades"] == [] and wednesday["news"] is thursday["news"] is None


def test_without_the_private_data_what_was_decided_stands(evening, monkeypatch):
    now, known = evening
    earlier = [{"after": a, "day": d, "shares": ["US_4"]} for a, d in ((0, "2026-11-30"), (5, "2026-12-07"), (10, "2026-12-14"), (15, "2026-12-21"))]
    monkeypatch.setattr(members, "known", lambda: False)
    monkeypatch.setattr(ideas, "listed_names", lambda: {})
    record = logged("2026-12-28", *earlier, shares=[{"market": "US", "ticker": "4", "name": "라", "reason": "S&P 500"}])
    out, parts = ideas.build(DUAL, [record], now, known([record], pool=set(), loaded=""), seoul("2026-12-30T18:35"))
    assert parts == earlier and (out["items"][0]["name"], out["items"][0]["reason"], out["items"][0]["weight_pct"], out["items"][0]["rank"]) == ("라", "S&P 500", 5, None)
    assert out["trades"] == [] and out["told"] == "2026-12-28" and out["next"] == out["as_of"] == "2026-12-30" and out["waiting"] == []
    # The database came later that evening. What it decides is told then, and traded from then on.
    again, _ = ideas.build(DUAL, [record], now, known([record]), seoul("2026-12-30T23:45"))
    assert again["next"] == "2027-01-08" and [(trade["market"], trade["day"]) for trade in again["trades"]] == [("US", "2026-12-31"), ("KR", "2027-01-04")]


def test_the_three_shares_are_told_from_their_first_evening_on(evening, monkeypatch):
    """Decided on New York's close of December 24, seen from Seoul on Monday the 28th, traded that night."""
    _, known = evening
    monkeypatch.setattr(members, "on", lambda day: {"SP500": {f"US_{k}" for k in range(9)}, "NASDAQ100": set(), "KOSPI200": set(), "KOSDAQ150": set()})
    monkeypatch.setattr(ideas, "listed_names", lambda: {f"US_{k}": f"회사{k}" for k in range(9)})
    monkeypatch.setattr(indices, "load_kospi", lambda: pd.Series(1.0, index=pd.bdate_range(end="2026-12-28", periods=300)))
    monkeypatch.setattr(indices, "load_sp500", lambda: pd.Series(1.0, index=pd.bdate_range(end="2026-12-24", periods=300)))
    american = quotes({"KR_1": 9.0, **{f"US_{k}": 1.0 + k for k in range(9)}}, end=dt.date(2026, 12, 28)).only(TOP3.markets)  # US_8 rose most
    assert american.shares == [f"US_{k}" for k in range(9)] and american.days[-1] == pd.Timestamp("2026-12-24")
    facts = known(pool=set(american.shares), loaded="2026-12-24")
    monday = seoul("2026-12-28T18:35")
    out, parts = ideas.build(TOP3, [], american, facts, monday)
    assert out["as_of"] == "2026-12-24" and out["next"] == "2026-12-31" and out["trend"] is None and parts[0]["shares"] == ["US_8", "US_7", "US_6"]
    assert [(i["name"], i["rank"], i["weight_pct"]) for i in out["items"]] == [("회사8", 1, 33.33), ("회사7", 2, 33.33), ("회사6", 3, 33.33)]  # no funds beside them
    assert [i["rank"] for i in out["waiting"]] == [4, 5, 6, 7, 8, 9] and out["items"][0]["gain_pct"] > out["items"][1]["gain_pct"] > 0
    assert out["trades"] == [{"market": "US", "day": "2026-12-28", "lines": ["새로 살 종목: 회사8, 회사7, 회사6"], "sell": [], "buy": ["8", "7", "6"]}] and out["news"] == ideas.BEGUN["top3"] and out["told"] == "2026-12-28"
    # The sixth place is good enough for a share that is held, the seventh is not.
    before = logged("2026-12-18", {"after": 0, "day": "2026-12-18", "shares": ["US_8", "US_3", "US_2"]})
    out, parts = ideas.build(TOP3, [before], american, facts, monday)
    assert parts[0]["shares"] == ["US_8", "US_7", "US_3"] and out["news"] is None
    assert out["trades"] == [{"market": "US", "day": "2026-12-28", "lines": ["팔 종목: 회사2", "새로 살 종목: 회사7", "계속 보유할 종목: 회사8, 회사3. 3종목의 금액이 다시 같아지게 사고팝니다."], "sell": ["2"], "buy": ["7"]}]
    quiet, _ = ideas.build(TOP3, [logged("2026-12-18", {"after": 0, "day": "2026-12-18", "shares": ["US_8", "US_7", "US_3"]})], american, facts, monday)
    assert quiet["trades"] == [] and quiet["told"] == "2026-12-28"  # the week was looked at, and nothing changes
    # Told once, it stays until New York has closed on it. Told after that night's open, it waits for the next one.
    told = [before, logged("2026-12-24", *parts, at="2026-12-28T18:40")]
    assert ideas.build(TOP3, told, american, facts, seoul("2026-12-29T05:59"))[0]["trades"] == out["trades"]
    late, _ = ideas.build(TOP3, [before], american, facts, seoul("2026-12-29T00:10"))
    assert [trade["day"] for trade in late["trades"]] == ["2026-12-29"]
    monkeypatch.setattr(indices, "load_sp500", lambda: pd.Series(1.0, index=pd.bdate_range(end="2026-12-28", periods=300)))
    later = quotes({"KR_1": 9.0, **{f"US_{k}": 1.0 + k for k in range(9)}}, end=dt.date(2026, 12, 28)).only(TOP3.markets)
    out, standing = ideas.build(TOP3, told, later, known(pool=set(later.shares), loaded="2026-12-24"), seoul("2026-12-29T18:35"))
    assert (out["as_of"], out["next"], out["trades"], out["told"], standing) == ("2026-12-28", "2026-12-31", [], "2026-12-28", parts) and out["waiting"]


def test_each_market_is_told_what_to_sell_and_buy():
    names = {"KR_1": "가", "KR_2": "나", "KR_3": "다", "US_4": "라"}

    def said(before, now):
        return {market: ideas.changes(PLAN, market, [{"shares": s} for s in before], [{"shares": s} for s in now], names)["lines"] for market in ("KR", "US")}
    assert said([[]], [[]]) == said([["KR_1"]], [["KR_1"]]) == {"KR": [], "US": []}
    assert said([[], []], [["KR_1", "KR_2"], []]) == {"KR": ["새로 살 종목: 가, 나"], "US": ["올웨더를 100%에서 95%로 줄입니다."]}
    assert said([["KR_1", "US_4"]], [[]]) == {"KR": ["팔 종목: 가"], "US": ["올웨더를 90%에서 100%로 늘립니다.", "팔 종목: 라"]}
    assert said([["KR_1", "US_4"], ["KR_1"]], [["US_4", "KR_3"], ["KR_1"]]) == {"KR": ["줄일 종목: 가", "새로 살 종목: 다"], "US": []}  # another part still wants the first


def test_a_held_share_stays_until_it_falls_out_of_the_wider_rank():
    many = quotes({f"KR_{i}": 1 + i / 100 for i in range(40)})  # KR_39 is the strongest
    fresh = live.decide(PLAN, many)
    assert set(fresh.shares) == {f"KR_{i}" for i in range(20, 40)} and fresh.shares[0] == "KR_39"
    later = live.decide(PLAN, many, {"KR_10", "KR_9"})  # the 30th stays, the 31st does not
    assert "KR_10" in later.shares and "KR_9" not in later.shares and len(later.shares) == 20 and "KR_20" not in later.shares


def test_each_share_follows_the_index_of_its_own_country():
    both = {"KR_1": 1.0, "US_1": 2.0}
    assert live.decide(PLAN, quotes(both)).shares == ("US_1", "KR_1")
    found = live.decide(PLAN, quotes(both, {"KR": -0.5}))
    assert found.shares == found.ranked == ("US_1",) and found.ahead == ("US_1", "KR_1") and found.gap["KR"] < 0 < found.gap["US"]
    assert live.decide(PLAN, quotes(both, {"US": -0.5})).shares == ("KR_1",) and live.decide(PLAN, quotes(both, {"KR": -0.5, "US": -0.5})).shares == ()


def test_an_average_is_the_one_a_chart_shows(monkeypatch):
    """A day on which only New York traded is no session of a Korean share: its 100-day line is one of 100 Korean closes."""
    now = quotes({"KR_1": 1.0, "US_1": 1.0})
    closed = np.arange(150, 300, 10)  # days off in Seoul, each repeating the close before it
    for name in ("close", "home"):
        now.fields[name][closed, 0] = now.fields[name][closed - 1, 0]
    kospi, sp500 = pd.Series(now.fields["home"][:, 0], index=now.days).drop(now.days[closed]), pd.Series(now.fields["home"][:, 1], index=now.days)
    monkeypatch.setattr(indices, "load_kospi", lambda: kospi)
    monkeypatch.setattr(indices, "load_sp500", lambda: sp500)
    own = live.replace(now, sessions=panel.sessions(now.days, now.shares))
    for day in (TODAY, now.days[290].date()):  # the second is a day off in Seoul
        cut = own.until(day)
        for market, level in {"KR": kospi[:pd.Timestamp(day)], "US": sp500[:pd.Timestamp(day)]}.items():
            assert live.decide(PLAN, cut).gap[market] == pytest.approx(100 * (level.iloc[-1] / level.iloc[-100:].mean() - 1))
    assert live.decide(PLAN, now).gap["KR"] != pytest.approx(live.decide(PLAN, own).gap["KR"], abs=0.1)


def test_only_the_strongest_american_members_are_priced(tmp_path, monkeypatch):
    names = {"SP500": [f"A{i:03}" for i in range(300)] + ["YOUNG"], "NASDAQ100": ["A299"], "KOSPI200": ["000001"], "KOSDAQ150": ["000002"]}
    monkeypatch.setattr(lake, "GOLD_IDEAS_LOG", tmp_path / "ideas")
    monkeypatch.setattr(naver, "DB", tmp_path / "none")
    assert universe.index_members(TODAY) == set() and universe.listed_names() == {} and universe.american_until() == ""
    for name in ("DB", "INDEX"):
        monkeypatch.setattr(naver, name, tmp_path / name)
        with closing(sqlite3.connect(tmp_path / name)) as db, db:
            db.execute("CREATE TABLE index_members (index_name, date, code, name)")
            db.executemany("INSERT INTO index_members VALUES (?, '2026-12-16', ?, ?)", [(index, code, f"{code} Inc") for index, codes in names.items() for code in codes])
    monkeypatch.setattr(members, "lists", lambda index: {pd.Timestamp("2026-12-16"): {f"{members.INDEXES[index]}_{code}" for code in names[index]}})
    now = quotes({f"US_{code}": 1 + i / 100 for i, code in enumerate(names["SP500"])})
    now.fields["close"][:-40, -1] = np.nan
    now.fields["close"][-5:, 298] *= 0.92  # one of the strongest fell under its average of 50 days: it may be above it tonight
    assert now.fields["close"][-1, 298] < now.fields["close"][-50:, 298].mean()
    frame = pd.DataFrame(now.fields["close"], index=now.days, columns=pd.Index(names["SP500"], name="ticker")).rename_axis("date").stack()
    monkeypatch.setattr(naver, "recent_daily", lambda market: pd.DataFrame({"close": frame}))
    monkeypatch.setattr(live, "levels", lambda: pd.DataFrame({"KR": 1.0, "US": 1.0}, index=now.days))
    monkeypatch.setattr(panel, "sessions", lambda days, shares: [])
    found = universe.index_members(TODAY)
    american = {ticker for market, ticker in found if market == "US"}
    assert {ticker for market, ticker in found if market == "KR"} == {"000001", "000002"}
    assert {f"A{i:03}" for i in range(151, 298)} | {"A298", "A299", "YOUNG"} <= american and "A000" not in american and len(american) < 170  # the order was a little different on earlier days
    assert universe.listed_names()["US_A000"] == "A000 Inc"


@pytest.mark.parametrize("name", ["report-rs", "steady-reports"])
def test_a_file_that_cannot_be_followed_is_refused(name):
    """One trades between two decisions, the other asks one index for every country's shares."""
    with pytest.raises(spec.SpecError):
        live.decide(spec.load(name).plan(), quotes({"KR_1": 1.0}))
