"""verdict/portfolio/ideas.py: what the strategy holds or would buy on today's prices."""

import datetime as dt
import json

import numpy as np
import pandas as pd
import pytest

from verdict import lake
from verdict.factory import live, spec
from verdict.portfolio import idea_record, ideas

TODAY = dt.date(2026, 12, 21)


def bars(last: float, end: str = "2026-12-21") -> pd.DataFrame:
    """A steady climb from 100 to `last` over 300 sessions."""
    close = pd.Series(np.linspace(100, last, 300), index=pd.bdate_range(end=end, periods=300))
    return pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1.0})


def test_shares_come_strongest_first_and_one_without_a_price_is_left_out(monkeypatch, capsys):
    prices = {"FAST": bars(400), "SLOW": bars(200)}
    monkeypatch.setattr(ideas, "quote", lambda market, ticker, today: prices.get(ticker))
    ranks = {"stocks": [{"market": "US", "ticker": "SLOW", "rs": 71.4}], "as_of": {"US": "2026-12-21"}}
    found = ideas.shares({"US_SLOW": 0.05, "US_GONE": 0.05, "US_FAST": 0.05}, {"US_FAST": {"name": "빠른", "reason": "리포트"}}, {"US": np.linspace(-20, 20, 100)}, ranks, 1300.0, TODAY)
    assert [(row["ticker"], row["name"], row["weight_pct"], row["rs"]) for row in found] == [("FAST", "빠른", 5, 99), ("SLOW", "SLOW", 5, 71)]  # a rank already published for this close is kept
    assert found[0]["price"] == 400 and found[0]["traded_krw"] == 1_000_000 and "US_GONE" in capsys.readouterr().out


def test_a_share_that_stopped_trading_has_no_price(tmp_path, monkeypatch):
    monkeypatch.setattr(lake, "SILVER_PRICES", tmp_path)
    for name, end in (("NOW", "2026-12-18"), ("HALTED", "2026-11-02")):
        bars(200, end).to_csv(tmp_path / f"US_{name}.csv", index_label="date")
    assert ideas.quote("US", "NOW", TODAY) is not None and ideas.quote("US", "HALTED", TODAY) is None and ideas.quote("US", "NEVER", TODAY) is None


def test_each_part_is_decided_once_on_its_own_day(monkeypatch):
    plan, asked = spec.load("steady-reports").plan(), []

    def decide(plan, quotes, held=frozenset()):
        asked.append((quotes, set(held)))
        return live.Decision(True, 3.0, ("KR_2",), ("KR_2", "KR_3"))
    monkeypatch.setattr(live, "decide", decide)
    quotes = type("Q", (), {"until": lambda self, day: day.isoformat()})()
    old = {"day": "2026-11-30", "up": True, "shares": ["KR_1"]}  # recorded before the money had parts
    before = idea_record.decided([{"as_of": "2026-12-23", "decided": {"steady": old}}, {"as_of": "2026-12-24"}], "2026-12-24")
    parts = live.decisions(plan, dt.date(2026, 12, 24), quotes, before, lambda day: True)
    assert [(p["after"], p["day"]) for p in parts] == [(0, "2026-11-30"), (5, "2026-12-07"), (10, "2026-12-14"), (15, "2026-12-21")]
    assert parts[0]["shares"] == ["KR_1"] and [a[0] for a in asked] == ["2026-12-07", "2026-12-14", "2026-12-21"]
    before = {p["after"]: p for p in parts}
    asked.clear()
    late = live.decisions(plan, dt.date(2026, 12, 30), quotes, before, lambda day: False)
    assert late == parts and not asked  # that day's closes are not in: what was decided before stands
    again = live.decisions(plan, dt.date(2026, 12, 30), quotes, before, lambda day: True)
    assert asked == [("2026-12-30", {"KR_1"})] and again[0]["ranked"] == ["KR_2", "KR_3"] and again[1:] == parts[1:]
    assert idea_record.decided([{"as_of": "2026-12-30", "decided": {"steady": again}}], "2026-12-29") == {}


def test_a_decision_stays_on_the_page_until_seoul_has_opened_on_it():
    # Decided on December 30, the last session of the year; Seoul opens again on January 4 while New York trades.
    days = {day: ideas.untraded_since(dt.date.fromisoformat(day)) for day in ("2026-12-30", "2026-12-31", "2027-01-04")}
    assert days["2026-12-30"] == days["2026-12-31"] == "2026-12-29" and days["2027-01-04"] >= "2026-12-30"


def test_a_month_is_not_decided_before_its_closes_are_in(monkeypatch):
    pool, day = [{"market": "KR", "ticker": str(n)} for n in range(5)], dt.date(2026, 12, 30)
    monkeypatch.setattr(ideas, "load_kospi", lambda: pd.Series(1.0, index=pd.to_datetime(["2026-12-29", "2026-12-30"])))
    monkeypatch.setattr(ideas, "quote", lambda market, ticker, today: bars(1.0, "2026-12-29"))
    assert not ideas.priced(day, day, pool)
    monkeypatch.setattr(ideas, "quote", lambda market, ticker, today: bars(1.0, "2026-12-30"))
    assert ideas.priced(day, day, pool)


def test_the_list_is_the_sum_of_its_parts(tmp_path, monkeypatch):
    day, plan = dt.date(2026, 12, 30), spec.load("steady-reports").plan()
    for name, doc in (("GOLD_MARKET_RS", {"stocks": [{"market": "KR", "ticker": "1", "name": "가", "rs": 90}], "as_of": {"KR": "2026-12-29", "US": "2026-12-29"}}),
                      ("GOLD_MARKET_STRENGTHS", {"strengths": {"KR": list(range(99)), "US": list(range(99))}})):
        (tmp_path / name).write_text(json.dumps(doc), encoding="utf-8")
        monkeypatch.setattr(lake, name, tmp_path / name)
    monkeypatch.setattr(ideas, "quote", lambda market, ticker, today: None if ticker == "GLDM" else bars(1.0, "2026-12-30"))
    monkeypatch.setattr(ideas, "load_usdkrw", lambda: pd.Series([1400.0], index=[pd.Timestamp("2026-12-29")]))
    monkeypatch.setattr(ideas, "load_kospi", lambda: pd.Series(1.0, index=pd.bdate_range(end=day, periods=3)))
    monkeypatch.setattr(ideas, "reported", lambda today: [{"market": "KR", "ticker": t, "name": n, "reason": ""} for t, n in (("1", "가나"), ("2", "나"))])
    parts = [{"after": a, "day": d, "up": bool(s), "shares": s} for a, d, s in
             ((0, "2026-12-30", ["KR_1", "KR_2"]), (5, "2026-12-07", ["KR_1"]), (10, "2026-12-14", []), (15, "2026-12-21", []))]
    monkeypatch.setattr(live, "decisions", lambda *args: parts)
    monkeypatch.setattr(live, "decide", lambda *args: live.Decision(True, 3.21, ("KR_2",), ("KR_2",)))
    old = [{**parts[0], "day": "2026-11-30", "up": False, "shares": []}, *parts[1:]]
    out, _ = ideas.build([{"as_of": "2026-12-28", "decided": {"steady": old}, "lists": {}}], quotes([1.0], end=day))
    weights = {i["ticker"]: i["weight_pct"] for i in out["items"]}
    assert plan.size == 0.05 and (weights["1"], weights["2"]) == (2.5, 1.25) and sum(weights.values()) == pytest.approx(100, abs=0.05)
    assert "SPYM" in weights and "SPY" not in weights and "GLD" in weights  # the cheaper share where it has a price
    assert out["decision"][0] == "자금의 4분의 1을 새로 판단했습니다." and "새로 살 종목: 가, 나" in out["decision"]
    assert out["trend"]["up"] and out["trend"]["next"] == "2027-01-08" and [p["up"] for p in out["trend"]["parts"]] == [True, True, False, False]
    assert [i["ticker"] for i in out["waiting"]] == ["2"] and (out["trend"]["gap"], out["usdkrw"]) == (3.2, 1400)


def test_the_decision_says_what_to_sell_and_buy():
    names = {"KR_1": "가", "KR_2": "나", "KR_3": "다"}
    funds, two = {"shares": []}, {"shares": ["KR_1", "KR_2"]}
    assert ideas.decision(None, two, names, 0.05) == []
    assert ideas.decision(funds, funds, names, 0.05) == ["변경 없음. 올웨더를 계속 보유합니다."]
    assert ideas.decision(funds, two, names, 0.05) == ["올웨더를 90%로 줄이고 주식 2종목을 삽니다.", "새로 살 종목: 가, 나"]
    assert ideas.decision(two, funds, names, 0.05) == ["주식을 모두 팔고 올웨더로 옮깁니다. 팔 종목: 가, 나"]
    assert ideas.decision(two, {"shares": ["KR_2", "KR_3"]}, names, 0.05) == ["팔 종목: 가", "새로 살 종목: 다", "계속 보유하는 1종목은 5%로 다시 맞춥니다."]


def quotes(rise: list[float], index: float = 1.0, days: int = 300, end: dt.date = TODAY) -> live.Quotes:
    steps = np.arange(days)[:, None]
    close = 100 * (1 + np.array(rise) * steps / days)
    shape = close.shape
    return live.Quotes(pd.bdate_range(end=end, periods=days), [f"KR_{i}" for i in range(len(rise))],
                       {"close": close, "high": close, "low": close, "report_age": np.zeros(shape), "index": 100 * (1 + index * steps / days)}, np.ones(shape, bool),
                       close, close, np.zeros(shape, bool))


def test_a_held_share_stays_until_it_falls_out_of_the_wider_rank():
    plan = spec.load("steady-reports").plan()
    many = quotes([1 + i / 100 for i in range(40)])  # KR_39 is the strongest
    fresh = live.decide(plan, many)
    assert fresh.up and set(fresh.shares) == {f"KR_{i}" for i in range(20, 40)} and fresh.shares[0] == "KR_39"
    later = live.decide(plan, many, {"KR_10", "KR_9"})  # the 30th stays, the 31st does not
    assert "KR_10" in later.shares and "KR_9" not in later.shares and len(later.shares) == 20 and "KR_20" not in later.shares
    down = live.decide(plan, quotes([1.0, 2.0], index=-0.5))
    assert not down.up and down.shares == () and down.ranked == ("KR_1", "KR_0")


def test_the_words_on_the_site_are_what_the_file_says():
    plan = spec.load("steady-reports").plan()
    text = (lake.ROOT / "apps" / "web" / "lib" / "sizing.ts").read_text(encoding="utf-8")
    assert f"코스피가 {live.average(plan)}일선 위면 최근 18개월 매수 리포트 종목 중 RS 상위 {plan.hold}종목을 {100 * plan.size:g}%씩" in text
    assert "report_age <= 378" in plan.filters and plan.rebalance == "monthly" and plan.parked == "allweather"


def test_a_file_that_trades_between_decisions_is_refused():
    with pytest.raises(spec.SpecError):
        live.decide(spec.load("report-rs").plan(), quotes([1.0]))
