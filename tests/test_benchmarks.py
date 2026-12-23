"""Top-10 baskets: month-ends are finished months, counts are split-consistent, weights reset each month."""

import pandas as pd
import pytest

from verdict.prices import benchmarks


def test_month_ends_skip_the_open_month_and_start_at_the_first_snapshot():
    calendar = pd.bdate_range("2019-11-25", "2020-02-05")
    ends = benchmarks.month_ends(calendar)
    assert list(ends) == ["2019-12", "2020-01"]
    assert ends["2019-12"] == pd.Timestamp("2019-12-31")


def test_split_basis_restates_earlier_counts_only():
    counts = pd.Series([100.0, 400.0], index=pd.to_datetime(["2020-06-30", "2020-09-30"]))
    splits = pd.Series([0.0, 4.0], index=pd.to_datetime(["2020-07-01", "2020-08-31"]))
    assert benchmarks.split_basis(counts, splits).tolist() == [400.0, 400.0]


def snapshot(month, date, tickers):
    return {"month": month, "date": date, "members": [{"ticker": t, "market": "US", "mcap": 1} for t in tickers]}


def test_equal_weight_rebalances_at_each_snapshot(monkeypatch):
    monkeypatch.setattr(benchmarks, "TOP_N", 2)
    monkeypatch.setattr(benchmarks, "MIN_PRICED", 2)
    calendar = pd.to_datetime(["2020-01-31", "2020-02-14", "2020-02-28", "2020-03-13"])
    prices = pd.DataFrame({"A": [10, 20, 20, 20], "B": [10, 10, 10, 10], "C": [5, 5, 5, 10]}, index=calendar, dtype=float)
    nav = benchmarks.equal_weight_nav([snapshot("2020-01", "2020-01-31", ["A", "B"]), snapshot("2020-02", "2020-02-28", ["B", "C"])],
                                      prices, calendar, "test")
    assert nav.tolist() == pytest.approx([1.0, 1.5, 1.5, 1.5 * (1 + 2) / 2])


def test_a_month_without_enough_prices_fails(monkeypatch):
    monkeypatch.setattr(benchmarks, "TOP_N", 2)
    calendar = pd.to_datetime(["2020-01-31", "2020-02-14"])
    prices = pd.DataFrame({"A": [10.0, 11.0]}, index=calendar)
    with pytest.raises(RuntimeError, match="members have a price"):
        benchmarks.equal_weight_nav([snapshot("2020-01", "2020-01-31", ["A", "B"])], prices, calendar, "test")


def test_sessions_the_vendor_has_not_delivered_are_left_out_not_flat(monkeypatch):
    monkeypatch.setattr(benchmarks, "TOP_N", 2)
    monkeypatch.setattr(benchmarks, "MIN_PRICED", 2)
    calendar = pd.to_datetime(["2020-01-31", "2020-02-03", "2020-02-04", "2020-02-05"])
    prices = pd.DataFrame({"A": [10, None, 20, None], "B": [10, 10, 10, None]}, index=calendar, dtype=float)
    nav = benchmarks.equal_weight_nav([snapshot("2020-01", "2020-01-31", ["A", "B"])], prices, calendar, "test")
    assert nav.index[-1] == calendar[2] and nav.tolist() == pytest.approx([1.0, 1.0, 1.5])
