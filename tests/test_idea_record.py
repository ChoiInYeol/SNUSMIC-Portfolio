"""verdict/portfolio/idea_record.py: picks are bought at an open nobody had seen, and sold as the list says."""

import datetime as dt
import json

import pandas as pd
import pytest

from verdict import lake
from verdict.backtest import costs
from verdict.factory.followed import DUAL, FOLLOWED, TOP3
from verdict.portfolio import idea_record

UTC = dt.timezone.utc
BUY, SELL = 1 - costs.BASE.buy, 1 - costs.BASE.sell


@pytest.fixture
def prices(tmp_path, monkeypatch):
    """Shares at 100 but for the days named, a dollar at 1,000 won, and funds of the indexes that end 2% higher."""
    monkeypatch.setattr(lake, "SILVER_PRICES", tmp_path)
    monkeypatch.setattr(lake, "GOLD_IDEAS_LOG", tmp_path / "ideas")
    flat = pd.Series(100.0, index=pd.bdate_range("2026-08-03", "2026-12-30"))
    monkeypatch.setattr(idea_record, "index_fund", lambda index: pd.DataFrame({"open": flat, "close": flat.where(flat.index < "2026-12-30", 102.0)}))
    monkeypatch.setattr(idea_record, "load_usdkrw", lambda: flat * 10)

    def write(name, changes=None, last="2026-12-30"):
        days = pd.bdate_range("2026-08-03", last)
        frame = pd.DataFrame({"open": 100.0, "high": 100.0, "low": 100.0, "close": 100.0, "volume": 1.0}, index=days)
        for day, row in (changes or {}).items():
            frame.loc[day, list(row)] = list(row.values())
        frame.to_csv(tmp_path / f"{name}.csv", index_label="date")
    return write


def listed(day, at, *tickers, market="KR"):
    return {"as_of": day, "recorded_at": at, "parts": {}, "shares": [{"market": market, "ticker": t, "name": t, "price": 1} for t in tickers]}


def test_an_open_that_had_passed_is_never_used(prices):
    prices("KR_000001", {"2026-12-22": {"open": 50.0}, "2026-12-30": {"close": 110.0}})
    # Recorded at 12:25 in Seoul on the 22nd: that day's open is history.
    (pick,) = idea_record.score(DUAL, [listed("2026-12-21", "2026-12-22T03:25:00+00:00", "000001")])["picks"]
    assert (pick["day"], pick["entry_date"], pick["status"]) == ("2026-12-21", "2026-12-23", "held")
    assert pick["return_pct"] == pytest.approx((1.1 * BUY - 1) * 100, abs=0.01) and pick["index_pct"] == 2


def test_an_american_share_is_counted_in_won(prices, monkeypatch):
    """Bought at the dollar of the day before, for the won's rate of a day is only known after New York has opened."""
    prices("US_A", {"2026-12-30": {"close": 110.0}})
    dollar = pd.Series({"2026-12-21": 1000.0, "2026-12-22": 1250.0, "2026-12-30": 1100.0}).rename(pd.Timestamp)
    monkeypatch.setattr(idea_record, "load_usdkrw", lambda: dollar)
    (pick,) = idea_record.score(TOP3, [listed("2026-12-21", "2026-12-22T09:40:00+00:00", "A", market="US")])["picks"]
    assert pick["entry_date"] == "2026-12-22" and pick["return_pct"] == pytest.approx((1.1 * 1.1 * BUY - 1) * 100, abs=0.01)
    assert pick["index_pct"] == pytest.approx((1.02 * 1.1 - 1) * 100, abs=0.01)  # its fund at the same open and the same dollar


def test_a_share_is_sold_when_a_list_goes_without_it_and_may_return(prices):
    prices("KR_000001", {"2026-12-23": {"close": 80.0}, "2026-12-24": {"open": 120.0}})
    prices("KR_000002")
    evening = "T11:00:00+00:00"
    out = idea_record.score(DUAL, [listed(d, d + evening, *shares) for d, shares in
                                   (("2026-12-21", ["000001"]), ("2026-12-22", ["000001"]), ("2026-12-23", ["000002"]), ("2026-12-28", ["000001", "000002"]))])
    again, other, first = out["picks"]
    assert (first["entry_date"], first["exit_date"], first["status"]) == ("2026-12-22", "2026-12-24", "sold")  # a fall alone sells nothing
    assert first["return_pct"] == pytest.approx((1.2 * BUY * SELL - 1) * 100, abs=0.01) and first["index_pct"] == 0
    assert (other["ticker"], other["entry_date"], other["status"]) == ("000002", "2026-12-24", "held")
    assert again["entry_date"] == "2026-12-29" and (out["since"], out["scored"]) == ("2026-12-21", 3)


def test_a_share_told_after_a_holiday_waits_for_its_first_open(prices):
    """On Monday evening in Seoul New York's last bar is that of Christmas Eve: there is no open to buy at yet."""
    prices("KR_000001", last="2026-12-24")
    out = idea_record.score(DUAL, [listed("2026-12-24", "2026-12-28T09:40:00+00:00", "000001")])
    assert out["scored"] == 0 and [(p["status"], p["entry_date"]) for p in out["picks"]] == [("waiting", None)]


def test_what_stands_on_a_close_is_written_once(prices):
    never, parts = {"after": 5, "day": "", "shares": []}, [{"after": 0, "day": "2026-11-30", "shares": ["US_A"]}, {"after": 5, "day": "2026-12-07", "shares": []}]
    share = {"market": "US", "ticker": "A", "name": "A", "price": 1, "reason": "S&P 500", "weight_pct": 5}
    day = {"as_of": "2026-12-21", "items": [share, {**share, "ticker": "SPYM"}]}  # a fund is no choice of the rule's
    idea_record.keep(DUAL, day, [parts[0], never], dt.datetime(2026, 12, 21, tzinfo=UTC))
    assert idea_record.logs(DUAL) == []  # a part of the money has never been decided: there is nothing to follow yet
    for hour in (9, 11):  # the same evening again adds nothing
        idea_record.keep(DUAL, day, parts, dt.datetime(2026, 12, 21, hour, tzinfo=UTC))
    (kept,) = idea_record.logs(DUAL)
    assert kept["recorded_at"].startswith("2026-12-21T09") and kept["parts"] == {0: parts[0], 5: parts[1]}
    assert kept["shares"] == [{"market": "US", "ticker": "A", "name": "A", "price": 1, "reason": "S&P 500"}]
    assert idea_record.score(DUAL, [kept]) == {"since": "2026-12-21", "scored": 0, "avg_return_pct": None, "avg_index_pct": None, "beat": 0, "picks": []}
    idea_record.keep(DUAL, day | {"as_of": "2026-12-18"}, parts, dt.datetime(2026, 12, 21, 12, tzinfo=UTC))
    assert idea_record.logs(DUAL) == [kept]  # on older prices nothing new is known


def test_what_a_later_run_decides_on_the_same_close_is_a_record_of_its_own(prices):
    """The first run of the evening lacked a source. What the second one tells is still to be traded until the session after it is over."""
    old, new = [{"after": 0, "day": "2026-12-18", "shares": []}], [{"after": 0, "day": "2026-12-24", "shares": []}]
    evening = {"as_of": "2026-12-24", "items": []}
    lake.GOLD_IDEAS_LOG.mkdir()
    before = {"as_of": "2026-12-24", "recorded_at": "2026-12-24T09:40:00+00:00", "decided": {"steady": []}, "lists": {"steady": []}}
    (lake.GOLD_IDEAS_LOG / "2026-12-24.json").write_text(json.dumps(before), encoding="utf-8")
    first, second = (dt.datetime(2026, 12, 28, hour, 30, tzinfo=UTC) for hour in (9, 12))  # 18:30 and 21:30 in Seoul
    idea_record.keep(DUAL, evening, old, first)
    idea_record.keep(DUAL, evening, new, second)
    assert [path.name for path in sorted(lake.GOLD_IDEAS_LOG.glob("*.json"))] == ["2026-12-24.json", "2026-12-24_2.json", "2026-12-24_3.json"]
    records = idea_record.logs(DUAL)  # the rule before it kept that evening too, and is not read here
    assert [r["parts"][0] for r in records] == [*old, *new] and idea_record.decided(records) == {0: new[0]}
    assert idea_record.told(records, old) == first and idea_record.told(records, new) == second and idea_record.told(records, [{"after": 0, "day": "2026-12-30"}]) is None
    night, noon = dt.datetime(2026, 12, 28, 21, tzinfo=UTC), dt.datetime(2026, 12, 29, 6, 30, tzinfo=UTC)  # New York closes, then Seoul
    assert idea_record.traded(records, "US", night - dt.timedelta(minutes=1)) == {} and idea_record.traded(records, "US", night) == {0: new[0]}
    assert idea_record.traded(records, "KR", night) == {} and idea_record.traded(records, "KR", noon) == {0: new[0]}


def test_every_strategy_has_begun():
    """Without a first decision there is nothing to show of a strategy, and the whole site waits for it: the first record of a new one is
    made before it is published (docs/STRATEGY.md)."""
    assert all(idea_record.logs(one) for one in FOLLOWED)


def test_each_strategy_keeps_its_own_record(prices):
    """Of one close both may decide, and neither writes over the other or reads what the other chose."""
    share = {"market": "US", "ticker": "A", "name": "A", "price": 1, "reason": "S&P 500", "weight_pct": 33.33}
    for one, day in ((DUAL, "2026-12-21"), (TOP3, "2026-12-21"), (TOP3, "2026-12-24")):
        idea_record.keep(one, {"as_of": day, "next": "2026-12-30", "items": [share]}, [{"after": 0, "day": "2026-12-18", "shares": ["US_A"]}], dt.datetime(2026, 12, 25, tzinfo=UTC))
    assert [r["as_of"] for r in idea_record.logs(DUAL)] == ["2026-12-21"] and [r["as_of"] for r in idea_record.logs(TOP3)] == ["2026-12-21", "2026-12-24"]
    assert (lake.GOLD_IDEAS_LOG / "2026-12-21.json").exists() and (lake.GOLD_IDEAS_LOG / "top3" / "2026-12-21.json").exists()


def test_the_rule_before_dual_momentum_hands_over_what_it_held(prices):
    assert idea_record.taken_over(DUAL) == idea_record.taken_over(TOP3) == {}
    lake.GOLD_IDEAS_LOG.mkdir()
    for day, shares in (("2026-12-23", ["KR_1"]), ("2026-12-24", ["KR_2"])):
        old = {"as_of": day, "recorded_at": f"{day}T09:40:00+00:00", "decided": {"steady": [{"after": 0, "day": "2026-11-30", "shares": shares}]}, "lists": {"steady": []}}
        (lake.GOLD_IDEAS_LOG / f"{day}.json").write_text(json.dumps(old), encoding="utf-8")
    assert idea_record.taken_over(DUAL) == {0: {"after": 0, "day": "", "shares": ["KR_2"]}} and idea_record.logs(DUAL) == [] and idea_record.taken_over(TOP3) == {}
