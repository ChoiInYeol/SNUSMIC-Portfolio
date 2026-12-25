"""verdict/portfolio/idea_record.py: picks are bought at an open nobody had seen, and sold as the list says."""

import datetime as dt

import pandas as pd
import pytest

from verdict import lake
from verdict.portfolio import idea_record

UTC = dt.timezone.utc


@pytest.fixture
def prices(tmp_path, monkeypatch):
    monkeypatch.setattr(lake, "SILVER_PRICES", tmp_path)
    monkeypatch.setattr(lake, "GOLD_IDEAS_LOG", tmp_path / "ideas")

    def write(name, changes=None, last="2026-12-30"):
        days = pd.bdate_range("2026-08-03", last)
        frame = pd.DataFrame({"open": 100.0, "high": 100.0, "low": 100.0, "close": 100.0, "volume": 1.0}, index=days)
        for day, row in (changes or {}).items():
            frame.loc[day, list(row)] = list(row.values())
        frame.to_csv(tmp_path / f"{name}.csv", index_label="date")
    for name in ("IDX_KOSPI", "IDX_US"):  # closes only, flat at 100 but for the last day
        write(name, {"2026-12-30": {"close": 102.0}})
        pd.read_csv(tmp_path / f"{name}.csv", index_col=0)[["close"]].to_csv(tmp_path / f"{name}.csv")
    return write


def listed(day, at, *tickers):
    return {"as_of": day, "recorded_at": at, "lists": {"dual": [{"market": "KR", "ticker": t, "name": t, "price": 1} for t in tickers]}}


def test_an_open_that_had_passed_is_never_used(prices):
    prices("KR_000001", {"2026-12-22": {"open": 50.0}, "2026-12-30": {"close": 110.0}})
    # Recorded at 12:25 in Seoul on the 22nd: that day's open is history.
    (pick,) = idea_record.score([listed("2026-12-21", "2026-12-22T03:25:00+00:00", "000001")])["picks"]
    assert pick["entry_date"] == "2026-12-23" and pick["status"] == "held"
    assert pick["return_pct"] == pytest.approx((1.1 * 0.997 - 1) * 100, abs=0.01) and pick["index_pct"] == 2


def test_a_share_is_sold_when_a_list_goes_without_it_and_may_return(prices):
    prices("KR_000001", {"2026-12-23": {"close": 80.0}, "2026-12-24": {"open": 120.0}})
    prices("KR_000002")
    evening = "T11:00:00+00:00"
    old_list = {"as_of": "2026-12-20", "recorded_at": "2026-12-20" + evening, "lists": {"reports": [{"market": "KR", "ticker": "000009", "name": "x"}]}}  # no longer published
    out = idea_record.score([old_list, *(listed(d, d + evening, *shares) for d, shares in
                             (("2026-12-21", ["000001"]), ("2026-12-22", ["000001"]), ("2026-12-23", ["000002"]), ("2026-12-28", ["000001", "000002"])))])
    again, other, first = out["picks"]
    assert (first["entry_date"], first["exit_date"], first["status"]) == ("2026-12-22", "2026-12-24", "sold")  # a fall alone sells nothing
    assert first["return_pct"] == pytest.approx((1.2 * 0.997**2 - 1) * 100, abs=0.01)
    assert (other["ticker"], other["entry_date"], other["status"]) == ("000002", "2026-12-24", "held")
    assert again["entry_date"] == "2026-12-29" and (out["since"], out["scored"]) == ("2026-12-21", 3)


def test_a_days_decisions_are_written_once(prices):
    parts = [{"after": 0, "day": "2026-11-30", "shares": ["US_A"]}, {"after": 5, "day": "2026-12-07", "shares": []}]
    share = {"market": "US", "ticker": "A", "name": "A", "price": 1, "reason": "S&P 500", "weight_pct": 5}
    day = {"as_of": "2026-12-21", "trend": {"next": "2026-12-30"}, "items": [share, {**share, "ticker": "SPYM"}]}  # a fund is no choice of the rule's
    idea_record.keep({**day, "trend": {"next": "2026-12-21"}}, parts, dt.datetime(2026, 12, 21, tzinfo=UTC))
    assert idea_record.logs() == []  # a decision of this close is still to come, and a record is never added to
    idea_record.keep(day, parts, dt.datetime(2026, 12, 22, tzinfo=UTC))
    idea_record.keep({**day, "items": []}, [], dt.datetime(2026, 12, 23, tzinfo=UTC))
    (kept,) = idea_record.logs()
    assert kept["recorded_at"].startswith("2026-12-22") and kept["decided"] == {"dual": parts}
    assert kept["lists"] == {"dual": [{"market": "US", "ticker": "A", "name": "A", "price": 1, "reason": "S&P 500"}]}
    assert idea_record.score([kept]) == {"since": "2026-12-21", "scored": 0, "avg_return_pct": None, "avg_index_pct": None, "beat": 0, "picks": []}


def test_the_rule_before_this_one_hands_over_what_it_held():
    old = [{"as_of": day, "decided": {"steady": [{"after": 0, "day": "2026-11-30", "shares": shares}]}} for day, shares in (("2026-12-23", ["KR_1"]), ("2026-12-24", ["KR_2"]))]
    assert idea_record.taken_over(old) == {0: {"after": 0, "day": "", "shares": ["KR_2"]}} and idea_record.decided(old, "2026-12-24") == {}
    assert idea_record.taken_over([{"as_of": "2026-12-22", "lists": {}}]) == {}
