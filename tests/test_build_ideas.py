"""verdict/portfolio/ideas.py: what the strategy holds or would buy on today's prices."""

import datetime as dt
import json
import sqlite3
from contextlib import closing

import numpy as np
import pandas as pd
import pytest

from verdict import lake
from verdict.backtest import allweather
from verdict.factory import live, panel, spec
from verdict.market import members, naver
from verdict.portfolio import idea_record, ideas, universe

TODAY = dt.date(2026, 12, 21)
PLAN = spec.load(live.FOLLOWED).plan()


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


def test_a_share_without_a_price_is_left_out(monkeypatch, capsys):
    prices = {"FAST": bars(400), "SLOW": bars(200), "HALTED": bars(200).iloc[40:].drop(bars(200).index[60:70])}
    monkeypatch.setattr(ideas, "quote", lambda market, ticker, today: prices.get(ticker))
    ranks = {"stocks": [{"market": "US", "ticker": "SLOW", "rs": 71.4}], "as_of": {"US": "2026-12-21"}}

    def found(weights):
        return ideas.shares(weights, {"US_FAST": {"name": "빠른", "reason": "S&P 500"}}, {"US": np.linspace(-20, 20, 100)}, ranks, 1300.0, TODAY)
    rows = found({"US_FAST": 0.05, "US_GONE": 0.05, "US_SLOW": 0.025})
    assert [(row["ticker"], row["name"], row["weight_pct"], row["rs"]) for row in rows] == [("FAST", "빠른", 5, 99), ("SLOW", "SLOW", 2.5, 71)]  # a rank already published for this close is kept
    assert rows[0]["price"] == 400 and rows[0]["traded_krw"] == 1_000_000 and "US_GONE" in capsys.readouterr().out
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
        return live.Decision(("KR_2",), ("KR_2", "KR_3"), ("KR_2", "KR_3", "US_4"), {"KR": 3.014, "US": -1.0})
    monkeypatch.setattr(live, "decide", decide)
    quotes = type("Q", (), {"until": lambda self, day: day.isoformat()})()
    # The rule before this one held a share. Its decision has no day here, so every part is decided anew, and may keep the share.
    before = idea_record.taken_over([{"decided": {"steady": [{"after": 0, "day": "2026-11-30", "shares": ["KR_1"]}]}}, {"lists": {}}])
    parts = live.decisions(PLAN, dt.date(2026, 12, 24), quotes, before, lambda day: "")
    assert [(p["after"], p["day"]) for p in parts] == [(0, "2026-11-30"), (5, "2026-12-07"), (10, "2026-12-14"), (15, "2026-12-21")]
    assert asked[0] == ("2026-11-30", {"KR_1"}) and parts[0] == {"after": 0, "day": "2026-11-30", "gap": {"KR": 3.01, "US": -1.0}, "shares": ["KR_2"], "ranked": ["KR_2", "KR_3"]}
    before = {p["after"]: p for p in parts}
    asked.clear()
    late = live.decisions(PLAN, dt.date(2026, 12, 30), quotes, before, lambda day: "no prices")
    assert late == parts and not asked and "no prices" in capsys.readouterr().out  # what was decided before stands
    again = live.decisions(PLAN, dt.date(2026, 12, 30), quotes, before, lambda day: "")
    assert asked == [("2026-12-30", {"KR_2"})] and again[1:] == parts[1:]
    assert idea_record.decided([{"as_of": "2026-12-30", "decided": {"dual": again}}], "2026-12-29") == {}


def test_a_decision_stays_on_the_page_until_seoul_has_opened_on_it():
    # Decided on December 30, the last session of the year; Seoul opens again on January 4 while New York trades.
    days = {day: ideas.untraded_since(dt.date.fromisoformat(day)) for day in ("2026-12-30", "2026-12-31", "2027-01-04")}
    assert days["2026-12-30"] == days["2026-12-31"] == "2026-12-29" and days["2027-01-04"] >= "2026-12-30"


def test_nothing_is_decided_from_a_part_of_the_pool(monkeypatch):
    monkeypatch.setattr(ideas, "closed_bar_end", lambda market, day: min(day, dt.date(2026, 12, 30 if market == "KR" else 29)))  # the evening of the 30th
    day, now = dt.date(2026, 12, 30), quotes({"KR_1": 1.0, "KR_2": 1.0, "US_1": 1.0}, end=dt.date(2026, 12, 30))
    now.fields["volume"][-1, 2] = 0  # New York has not traded on the 30th yet
    levels, pool = {market: pd.Series(1.0, index=now.days) for market in ideas.HOME}, {"KR_1", "KR_2", "US_1"}

    def missing(loaded="2026-12-29", pool=pool, levels=levels):
        return ideas.lacking(day, ideas.priced(now, pool, levels), loaded)
    assert missing() == "" and "is not there" in missing("") and "ends on 2026-12-28" in missing("2026-12-28")
    assert "50%" in missing(pool=pool | {"US_NEVER"}) and "KOSPI" in missing(levels=levels | {"KR": levels["KR"][:-1]})
    assert ideas.lacking(day, ideas.priced(now, set(), levels))  # nothing is waiting either while nobody knows the members


@pytest.fixture
def evening(tmp_path, monkeypatch):
    """The files and prices build() reads on December 30: every share has a price but for the cheap gold fund."""
    for name, doc in (("GOLD_MARKET_RS", {"stocks": [{"market": "KR", "ticker": "1", "name": "가", "rs": 90}], "unranked": [], "as_of": {"KR": "2026-12-29", "US": "2026-12-29"}}),
                      ("GOLD_MARKET_STRENGTHS", {"strengths": {"KR": list(range(99)), "US": list(range(99))}})):
        (tmp_path / name).write_text(json.dumps(doc), encoding="utf-8")
        monkeypatch.setattr(lake, name, tmp_path / name)
    pd.DataFrame([{"rating_class": "buy", "report_date": "2026-09-08", "market": "KR", "ticker": t, "school": "star", "display_name": n} for t, n in (("1", "가나"), ("2", "나"))]).to_csv(tmp_path / "reports.csv")
    monkeypatch.setattr(lake, "GOLD_REPORT_PERFORMANCE", tmp_path / "reports.csv")
    monkeypatch.setattr(ideas, "quote", lambda market, ticker, today: None if ticker == "GLDM" else bars(1.0, "2026-12-30"))
    monkeypatch.setattr(ideas, "load_usdkrw", lambda: pd.Series([1400.0], index=[pd.Timestamp("2026-12-29")]))
    now = quotes({"KR_1": 3.0, "KR_2": 1.0, "US_4": 2.0}, {"US": -0.5}, end=dt.date(2026, 12, 30))
    monkeypatch.setattr(ideas, "HOME", {market: (index, lambda: pd.Series(1.0, index=now.days)) for market, (index, _) in ideas.HOME.items()})
    monkeypatch.setattr(ideas, "closed_bar_end", lambda market, day: day)
    monkeypatch.setattr(ideas, "listed_names", lambda: {"US_4": "라"})
    monkeypatch.setattr(ideas, "american_until", lambda: "2026-12-30")
    monkeypatch.setattr(members, "known", lambda: True)
    monkeypatch.setattr(members, "on", lambda day: {"SP500": {"US_4"}, "NASDAQ100": {"US_4"}, "KOSPI200": {"KR_1"}, "KOSDAQ150": set()})
    return now, {"KR_1", "US_4"}


def test_the_list_is_the_sum_of_its_parts(evening):
    earlier = [{"after": a, "day": d, "shares": s} for a, d, s in ((0, "2026-11-30", []), (5, "2026-12-07", ["KR_1"]), (10, "2026-12-14", []), (15, "2026-12-21", []))]
    out, parts = ideas.build(PLAN, [{"as_of": "2026-12-28", "decided": {"dual": earlier}, "lists": {}}], *evening)
    assert parts[0]["day"] == "2026-12-30" and parts[0]["shares"] == ["KR_1", "KR_2"] and parts[1:] == earlier[1:]  # the S&P 500 is below its average
    weights = {i["ticker"]: i["weight_pct"] for i in out["items"]}
    assert PLAN.size == 0.05 and (weights["1"], weights["2"]) == (2.5, 1.25) and sum(weights.values()) == pytest.approx(100, abs=0.05)
    assert "SPYM" in weights and "SPY" not in weights and "GLD" in weights  # the cheaper share where it has a price
    assert out["decision"] == ["자금의 25%를 새로 판단했습니다.", "올웨더를 98.75%에서 96.25%로 줄입니다.", "새로 살 종목: 나", "늘릴 종목: 가"]
    assert [(m["index"], m["up"], m["gap"]) for m in out["trend"]["markets"]] == [("KOSPI", True, 9.0), ("SP500", False, -14.1)] and out["trend"]["average"] == 100
    assert out["trend"]["next"] == "2027-01-08" and [p["stocks_pct"] for p in out["trend"]["parts"]] == [10, 5, 0, 0]
    assert [(i["ticker"], i["name"], i["reason"]) for i in out["waiting"]] == [("4", "라", "S&P 500, 나스닥 100")]  # bought once its index is up
    assert [i["reason"] for i in out["items"][:2]] == ["코스피 200, 성균관대 STAR 매수 리포트 2026.09.08", "성균관대 STAR 매수 리포트 2026.09.08"] and out["usdkrw"] == 1400


def test_the_first_evening_says_that_the_rule_changed(evening):
    old = {"as_of": "2026-12-24", "decided": {"steady": [{"after": a, "day": "2026-12-07", "shares": ["KR_9"] if a else []} for a in PLAN.after]}, "lists": {"steady": []}}
    out, parts = ideas.build(PLAN, [old], *evening)
    assert out["decision"][0].startswith("전략이 '리포트 듀얼 모멘텀'에서 '듀얼 모멘텀'으로 바뀌었습니다.") and out["decision"][0].endswith("자금 전부를 새로 판단했습니다.")
    assert "팔 종목: 9" in out["decision"] and "새로 살 종목: 가, 나" in out["decision"]
    later, _ = ideas.build(PLAN, [old, {"as_of": "2026-12-29", "decided": {"dual": parts}, "lists": {}}], *evening)
    assert later["decision"] == []


def test_without_the_private_data_what_was_decided_stands(evening, monkeypatch):
    now, _ = evening
    earlier = [{"after": a, "day": d, "shares": ["US_4"]} for a, d in ((0, "2026-11-30"), (5, "2026-12-07"), (10, "2026-12-14"), (15, "2026-12-21"))]
    monkeypatch.setattr(members, "known", lambda: False)
    monkeypatch.setattr(ideas, "listed_names", lambda: {})
    monkeypatch.setattr(ideas, "american_until", lambda: "")
    record = {"as_of": "2026-12-28", "decided": {"dual": earlier}, "lists": {"dual": [{"market": "US", "ticker": "4", "name": "라", "reason": "S&P 500"}]}}
    out, parts = ideas.build(PLAN, [record], now, set())
    assert parts == earlier and (out["items"][0]["name"], out["items"][0]["reason"], out["items"][0]["weight_pct"]) == ("라", "S&P 500", 5)
    assert out["decision"] == [ideas.WAITS] and out["trend"]["next"] == out["as_of"] == "2026-12-30" and out["waiting"] == []


def test_the_decision_says_what_to_sell_and_buy():
    names, size = {"KR_1": "가", "KR_2": "나", "KR_3": "다"}, 0.05

    def said(before, now):
        return ideas.changes([{"shares": s} for s in before], [{"shares": s} for s in now], names, size)
    assert said([[]], [[]]) == ["변경 없음. 올웨더를 계속 보유합니다."] and said([["KR_1"]], [["KR_1"]]) == ["변경 없음. 보유 종목이 그대로입니다."]
    assert said([[], []], [["KR_1", "KR_2"], []]) == ["올웨더를 100%에서 95%로 줄입니다.", "새로 살 종목: 가, 나"]
    assert said([["KR_1", "KR_2"]], [[]]) == ["올웨더를 90%에서 100%로 늘립니다.", "팔 종목: 가, 나"]
    assert said([["KR_1", "KR_2"], ["KR_1"]], [["KR_2", "KR_3"], ["KR_1"]]) == ["줄일 종목: 가", "새로 살 종목: 다"]  # another part still wants the first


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
    monkeypatch.setattr("verdict.prices.indices.load_kospi", lambda: kospi)
    monkeypatch.setattr("verdict.prices.indices.load_sp500", lambda: sp500)
    own = live.replace(now, sessions=panel.sessions(now.days, now.shares))
    for day in (TODAY, now.days[290].date()):  # the second is a day off in Seoul
        cut = own.until(day)
        for market, level in {"KR": kospi[:pd.Timestamp(day)], "US": sp500[:pd.Timestamp(day)]}.items():
            assert live.decide(PLAN, cut).gap[market] == pytest.approx(100 * (level.iloc[-1] / level.iloc[-100:].mean() - 1))
    assert live.decide(PLAN, now).gap["KR"] != pytest.approx(live.decide(PLAN, own).gap["KR"], abs=0.1)


def test_only_the_strongest_american_members_are_priced(tmp_path, monkeypatch):
    names = {"SP500": [f"A{i:03}" for i in range(100)] + ["YOUNG"], "NASDAQ100": ["A099"], "KOSPI200": ["000001"], "KOSDAQ150": ["000002"]}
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
    frames = {field: pd.DataFrame(now.fields["close"], index=now.days, columns=pd.Index(names["SP500"], name="ticker")).rename_axis("date").stack() for field in ("close", "high")}
    monkeypatch.setattr(naver, "recent_daily", lambda market: pd.DataFrame(frames))
    monkeypatch.setattr(live, "levels", lambda: pd.DataFrame({"KR": 1.0, "US": 1.0}, index=now.days))  # an index that goes nowhere: what is ahead still counts
    monkeypatch.setattr(panel, "sessions", lambda days, shares: [])
    found = universe.index_members(TODAY)
    american = {ticker for market, ticker in found if market == "US"}
    assert {ticker for market, ticker in found if market == "KR"} == {"000001", "000002"}
    assert {f"A{i:03}" for i in range(40, 100)} | {"YOUNG"} <= american and "A000" not in american and len(american) < 70  # the order was a little different on earlier days
    assert universe.listed_names()["US_A000"] == "A000 Inc"


def test_the_words_on_the_site_are_what_the_file_says():
    text = (lake.ROOT / "apps" / "web" / "lib" / "sizing.ts").read_text(encoding="utf-8")
    average, funds = live.average(PLAN), {allweather.SMALLER.get(ticker, ticker): weight for ticker, weight in allweather.WEIGHTS.items()}
    assert f"코스피가 {average}일선보다 높을 때만 국내 종목을, S&P 500이 {average}일선보다 높을 때만 미국 종목을 보유합니다." in text
    assert f"1위부터 {100 * PLAN.size:g}%씩 새로 사서 {PLAN.hold}종목을 채웁니다" in text and f"{PLAN.hold * PLAN.keep:g}위 밖" in text
    assert "5, 10, 15거래일 뒤" in text and PLAN.after == (0, 5, 10, 15) and PLAN.rebalance == "monthly" and PLAN.reweight
    assert "in_index | (report_age <= 378)" in PLAN.filters and "최근 18개월" in text
    assert "close > mean(close, 50)" in PLAN.filters and "50일선보다 높고" in text and "close >= 0.85 * max(high, 252)" in PLAN.filters and "52주 최고가의 85% 이상" in text
    assert PLAN.score.startswith("0.4 * change(close, 63) + 0.2 *") and "3개월 수익률의 40%에 6개월, 9개월, 12개월 수익률의 20%씩" in text
    assert PLAN.parked == "allweather" and ", ".join(f"{ticker} {100 * weight:g}%" for ticker, weight in funds.items()) in text


@pytest.mark.parametrize("name", ["report-rs", "steady-reports"])
def test_a_file_that_cannot_be_followed_is_refused(name):
    """One trades between two decisions, the other asks one index for every country's shares."""
    with pytest.raises(spec.SpecError):
        live.decide(spec.load(name).plan(), quotes({"KR_1": 1.0}))
