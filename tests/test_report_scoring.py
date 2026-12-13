"""A report is scored from its own publication price, and only over horizons that have elapsed."""
import datetime as dt

import pandas as pd

import build_report_performance as perf


def report(day: str) -> perf.ParsedReport:
    return perf.ParsedReport(
        source_file="x.md", school="smic", report_type="company", ocr_recovered=False, report_date=day,
        authored_date=day, filename_date=day, market="KR", company="테스트", ticker="000001", exchange="KOSPI",
        rating="Buy", target_price=None, target_price_raw=None, report_current_price=None,
        report_current_price_raw=None, stated_upside_pct=None)


def frame(start: str, end: str) -> pd.DataFrame:
    index = pd.bdate_range(start, end)
    close = pd.Series(range(100, 100 + len(index)), index=index, dtype=float)
    return pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1.0})


def test_history_that_starts_long_after_publication_is_unpriced():
    row = perf.evaluate_report(report("2010-03-02"), frame("2014-08-22", "2024-12-31"), dt.date(2024, 12, 31))
    assert row.data_issue == "no_price_on_or_after_report_date" and row.return_latest_pct is None


def test_a_holiday_gap_still_scores_from_the_first_session_after_publication():
    row = perf.evaluate_report(report("2024-02-08"), frame("2024-02-13", "2024-12-31"), dt.date(2024, 12, 31))
    assert row.data_issue is None and row.first_trade_date == "2024-02-13"


def test_horizons_that_have_not_elapsed_stay_unknown():
    row = perf.evaluate_report(report("2024-10-01"), frame("2024-01-02", "2024-12-31"), dt.date(2024, 12, 31))
    assert row.return_30d_pct is not None and row.return_90d_pct is not None
    assert row.return_180d_pct is None and row.return_365d_pct is None
    assert row.return_latest_pct is not None


def test_a_bonus_issue_after_publication_rescales_the_target_into_adjusted_prices():
    # Printed: price 190,000, target 250,000 (+32%). A later 1:1 bonus issue halves the adjusted history,
    # so the adjusted publication price is ~95,000; the target must be halved with it, not kept at 250,000.
    r = report("2023-02-13")
    r.target_price, r.target_price_raw = 250_000.0, "250,000원"
    r.report_current_price, r.report_current_price_raw = 95_000.0, "190,000원"
    perf.apply_target_sanity([r])
    assert r.target_price == 125_000.0
    assert "target_split_adjusted" in r.qa_flags
    assert round(r.stated_upside_pct) == 32
