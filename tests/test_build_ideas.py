"""scripts/build_ideas.py: what each rule holds or would buy on today's prices."""
import datetime as dt

import build_ideas as ideas
import lake
import numpy as np
import pandas as pd
import pytest
from factory import live, spec

TODAY = dt.date(2026, 12, 21)


def bars(last: float, end: str = "2026-12-21") -> pd.DataFrame:
    """A steady climb from 100 to `last` over 300 sessions."""
    close = pd.Series(np.linspace(100, last, 300), index=pd.bdate_range(end=end, periods=300))
    return pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1.0})


def test_the_strongest_shares_in_a_trend_come_first_with_their_stop(monkeypatch):
    prices = {"FAST": bars(400), "SLOW": bars(200), "FLAT": bars(101), "HALTED": bars(500, "2026-11-02")}
    monkeypatch.setattr(ideas, "load_prices", lambda ticker, market: prices.get(ticker))
    pool = [{"market": "US", "ticker": t, "name": t, "reason": ""} for t in ("SLOW", "FLAT", "HALTED", "MISSING", "FAST")]
    found = ideas.leaders(pool, {"US": np.linspace(-20, 20, 100)}, TODAY)
    assert [row["ticker"] for row in found] == ["FAST", "SLOW"]
    assert found[0]["price"] == 400 and found[0]["stop"] == 368 and found[0]["rs"] == 99


def test_a_share_too_weak_for_its_market_is_left_out(monkeypatch):
    monkeypatch.setattr(ideas, "load_prices", lambda ticker, market: bars(200))
    pool = [{"market": "KR", "ticker": "000001", "name": "가", "reason": ""}]
    assert ideas.leaders(pool, {"KR": np.linspace(0, 1000, 100)}, TODAY) == []


def test_an_index_list_holds_its_shares_or_the_parked_funds(monkeypatch):
    monkeypatch.setattr(ideas, "load_prices", lambda ticker, market: None if ticker == "DBC" else bars(200))
    trend = {"held": 20, "parked": {"SPY": 0.3, "DBC": 0.075}}
    state = {"up": True, "shares": [{"ticker": "000001", "name": "가", "rs": 97}]}
    (share,) = ideas.index_items(state, trend, {"000001": "은행"}, TODAY)
    assert (share["market"], share["weight_pct"], share["rs"], share["stop"], share["reason"]) == ("KR", 5, 97, None, "은행")
    (fund,) = ideas.index_items({**state, "up": False}, trend, {}, TODAY)  # the one without a price is left out, not guessed
    assert (fund["market"], fund["ticker"], fund["weight_pct"], fund["rs"]) == ("US", "SPY", 30, None)


def test_a_month_is_decided_once_and_the_next_one_goes_on_from_it(monkeypatch):
    asked = []

    def decide(plan, quotes, held=frozenset()):
        asked.append((quotes, set(held)))
        return live.Decision(True, 3.0, ("KR_000002",), ("KR_000002",))
    monkeypatch.setattr(live, "recent", lambda day: day)
    monkeypatch.setattr(live, "decide", decide)
    november = {"day": "2026-11-30", "up": True, "shares": ["KR_000001"]}
    records = [{"as_of": "2026-11-30", "decided": {"steady": november}}, {"as_of": "2026-12-01"}]
    pool = [{"market": "KR", "ticker": str(n)} for n in range(5)]
    monkeypatch.setattr(ideas, "load_kospi", lambda: pd.Series(1.0, index=pd.to_datetime(["2026-12-29", "2026-12-30"])))
    monkeypatch.setattr(ideas, "quote", lambda market, ticker, today: bars(1.0, "2026-12-29"))
    assert ideas.steady(None, TODAY, records, pool) is november and not asked
    assert ideas.steady(None, dt.date(2026, 12, 30), records, pool) is november and not asked  # the shares' closes are a day old
    monkeypatch.setattr(ideas, "quote", lambda market, ticker, today: bars(1.0, "2026-12-30"))
    assert ideas.steady(None, dt.date(2026, 12, 30), records, pool) == {"day": "2026-12-30", "up": True, "shares": ["KR_000002"]}
    assert asked == [(pd.Timestamp("2026-12-30"), {"KR_000001"})]
    ideas.steady(None, dt.date(2026, 11, 27), records, pool)  # an earlier day never reads a later decision
    assert asked[-1] == (pd.Timestamp("2026-10-30"), set())


def test_the_decision_says_what_to_sell_and_buy():
    names = {"KR_1": "가", "KR_2": "나", "KR_3": "다"}
    funds, two = {"shares": []}, {"shares": ["KR_1", "KR_2"]}
    assert ideas.decision(None, two, names, 0.05) == []
    assert ideas.decision(funds, funds, names, 0.05) == ["변경 없음. 올웨더를 계속 보유합니다."]
    assert ideas.decision(funds, two, names, 0.05) == ["올웨더를 90%로 줄이고 주식 2종목을 삽니다.", "새로 살 종목: 가, 나"]
    assert ideas.decision(two, funds, names, 0.05) == ["주식을 모두 팔고 올웨더로 옮깁니다. 팔 종목: 가, 나"]
    assert ideas.decision(two, {"shares": ["KR_2", "KR_3"]}, names, 0.05) == ["팔 종목: 가", "새로 살 종목: 다", "계속 보유하는 1종목은 5%로 다시 맞춥니다."]


def quotes(rise: list[float], index: float = 1.0, days: int = 300) -> live.Quotes:
    steps = np.arange(days)[:, None]
    close = 100 * (1 + np.array(rise) * steps / days)
    shape = close.shape
    return live.Quotes(pd.bdate_range("2025-01-01", periods=days), [f"KR_{i}" for i in range(len(rise))],
                       {"close": close, "high": close, "low": close, "report_age": np.zeros(shape), "index": 100 * (1 + index * steps / days)}, np.ones(shape, bool))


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


def test_the_index_average_is_the_rules_own():
    import index_trend
    assert ideas.INDEX_AVERAGE == index_trend.AVERAGE


def test_a_file_that_trades_between_decisions_is_refused():
    with pytest.raises(spec.SpecError):
        live.decide(spec.load("report-rs").plan(), quotes([1.0]))
