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
        frame.loc[:"2026-12-18", ["open", "close"]] = 90.0  # so the 50-day average stays under 100
        for day, row in (changes or {}).items():
            frame.loc[day, list(row)] = list(row.values())
        frame.to_csv(tmp_path / f"{name}.csv", index_label="date")
    for name in ("IDX_KOSPI", "IDX_US"):  # closes only, flat at 100 but for the last day
        write(name, {"2026-12-30": {"close": 102.0}})
        pd.read_csv(tmp_path / f"{name}.csv", index_col=0)[["close"]].to_csv(tmp_path / f"{name}.csv")
    return write


def listed(day, at, *tickers):
    return {"as_of": day, "recorded_at": at, "lists": {"reports": [{"market": "KR", "ticker": t, "name": t, "price": 1} for t in tickers]}}


def test_an_open_that_had_passed_is_never_used(prices):
    prices("KR_000001", {"2026-12-22": {"open": 50.0}, "2026-12-30": {"close": 110.0}})
    # Recorded at 12:25 in Seoul on the 22nd: that day's open is history.
    (pick,) = idea_record.score([listed("2026-12-21", "2026-12-22T03:25:00+00:00", "000001")])["reports"]["picks"]
    assert pick["entry_date"] == "2026-12-23" and pick["status"] == "held"
    assert pick["return_pct"] == pytest.approx((1.1 * 0.997 - 1) * 100, abs=0.01) and pick["index_pct"] == 2


def test_a_fall_of_eight_percent_sells_at_the_next_open_and_the_share_may_return(prices):
    prices("KR_000001", {"2026-12-23": {"close": 91.0}, "2026-12-24": {"open": 95.0}})
    evening = "T11:00:00+00:00"
    days = [listed(d, d + evening, "000001") for d in ("2026-12-21", "2026-12-22", "2026-12-23", "2026-12-28")]
    out = idea_record.score(days)["reports"]
    again, first = out["picks"]
    assert (first["entry_date"], first["exit_date"], first["status"]) == ("2026-12-22", "2026-12-24", "sold")
    assert first["return_pct"] == pytest.approx((0.95 * 0.997**2 - 1) * 100, abs=0.01)
    assert again["entry_date"] == "2026-12-29" and out["scored"] == 2


def test_a_monthly_share_is_sold_when_a_list_goes_without_it(prices):
    prices("KR_000001", {"2026-12-23": {"close": 80.0}, "2026-12-29": {"open": 120.0}})
    prices("KR_000002")

    def month(day, *tickers):
        return {**listed(day, day + "T11:00:00+00:00"), "lists": {"steady": [{"market": "KR", "ticker": t, "name": t} for t in tickers]}}
    out = idea_record.score([month("2026-12-21", "000001"), month("2026-12-22", "000001"), month("2026-12-28", "000002")])["steady"]
    new, old = out["picks"]
    assert (old["entry_date"], old["exit_date"], old["status"]) == ("2026-12-22", "2026-12-29", "sold")  # a fall alone sells nothing
    assert old["return_pct"] == pytest.approx((1.2 * 0.997**2 - 1) * 100, abs=0.01)
    assert (new["entry_date"], new["status"]) == ("2026-12-29", "held")


def test_a_days_lists_are_written_once(prices):
    decided = {"steady": {"day": "2026-11-30", "up": False, "shares": []}}
    day = {"as_of": "2026-12-21", "decided": decided, "lists": {"signal": [], "steady": [], "reports": [{"market": "US", "ticker": "A", "name": "A", "price": 1, "stop": 1}]}}
    idea_record.keep(day, dt.datetime(2026, 12, 22, tzinfo=UTC))
    idea_record.keep({**day, "lists": {"reports": []}}, dt.datetime(2026, 12, 23, tzinfo=UTC))
    (kept,) = idea_record.logs()
    assert kept["recorded_at"].startswith("2026-12-22") and kept["decided"] == decided
    assert kept["lists"] == {"steady": [], "reports": [{"market": "US", "ticker": "A", "name": "A", "price": 1}]}
    assert idea_record.score([kept])["reports"] == {"since": "2026-12-21", "scored": 0, "waiting": 0, "avg_return_pct": None, "avg_index_pct": None, "beat": 0, "picks": []}
