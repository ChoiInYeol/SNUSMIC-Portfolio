"""A report is scored from its own publication price, and only over horizons that have elapsed."""

import datetime as dt
from pathlib import Path

import pandas as pd

from verdict import lake
from verdict.prices import marcap
from verdict.reports import corrections, dates, model, score, targets


def report(day: str) -> model.ParsedReport:
    return model.ParsedReport(
        source_file="x.md", school="smic", report_type="company", ocr_recovered=False, report_date=day,
        authored_date=day, filename_date=day, market="KR", company="테스트", ticker="000001", exchange="KOSPI",
        rating="Buy", target_price=None, target_price_raw=None, report_current_price=None,
        report_current_price_raw=None, stated_upside_pct=None)


def frame(start: str, end: str) -> pd.DataFrame:
    index = pd.bdate_range(start, end)
    close = pd.Series(range(100, 100 + len(index)), index=index, dtype=float)
    return pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1.0})


def test_history_that_starts_long_after_publication_is_unpriced():
    row = score.evaluate_report(report("2010-03-02"), frame("2014-08-22", "2024-12-31"), dt.date(2024, 12, 31))
    assert row.data_issue == "no_price_on_or_after_report_date" and row.return_latest_pct is None


def test_a_holiday_gap_still_scores_from_the_first_session_after_publication():
    row = score.evaluate_report(report("2024-02-08"), frame("2024-02-13", "2024-12-31"), dt.date(2024, 12, 31))
    assert row.data_issue is None and row.first_trade_date == "2024-02-13"


def test_horizons_that_have_not_elapsed_stay_unknown():
    row = score.evaluate_report(report("2024-10-01"), frame("2024-01-02", "2024-12-31"), dt.date(2024, 12, 31))
    assert row.return_30d_pct is not None and row.return_90d_pct is not None
    assert row.return_180d_pct is None and row.return_365d_pct is None
    assert row.return_latest_pct is not None


def targeted(day: str, target: float, printed: str, market_price: float, market: str = "KR") -> model.ParsedReport:
    r = report(day)
    r.market, r.target_price, r.target_price_raw = market, target, f"{target:,.0f}"
    r.report_current_price, r.report_current_price_raw = market_price, printed
    return r


def flat(price: float, start: str = "2022-01-03", end: str = "2024-12-31") -> pd.DataFrame:
    return pd.DataFrame({"close": price}, index=pd.bdate_range(start, end))


def rescaled(r: model.ParsedReport, prices: pd.DataFrame, raw: pd.Series | None, monkeypatch) -> model.ParsedReport:
    monkeypatch.setattr(marcap, "closes", lambda code: pd.Series(dtype=float, index=pd.DatetimeIndex([])) if raw is None else raw)
    basis = targets.rescale_targets([r], {(r.market, r.ticker): prices})
    targets.apply_target_sanity([r], basis)
    return r


def test_a_bonus_issue_after_publication_rescales_the_target_into_adjusted_prices(monkeypatch):
    # Printed: price 190,000, target 250,000 (+32%). A later 1:1 bonus issue halves the adjusted history,
    # so the adjusted publication price is 95,000; the target must be halved with it, not kept at 250,000.
    r = rescaled(targeted("2023-02-13", 250_000.0, "190,000원", 95_000.0), flat(95_000.0), flat(190_000.0)["close"], monkeypatch)
    assert r.target_price == 125_000.0 and round(r.stated_upside_pct) == 32
    assert "target_split_adjusted" in r.qa_flags


def test_a_reverse_split_does_not_make_the_target_look_already_reached(monkeypatch):
    r = rescaled(targeted("2022-05-25", 13.1, "$8.25", 82.5, market="US"), flat(82.5), None, monkeypatch)
    assert r.target_price == 131.0


def test_a_price_that_moved_before_a_late_upload_is_not_a_split(monkeypatch):
    # Written at 124,000 in September, uploaded in December at 80,000.
    prices = flat(124_000.0)
    prices.loc["2024-12-01":] = 80_000.0
    for market, raw in (("KR", prices["close"]), ("US", None)):
        r = targeted("2024-12-09", 195_000.0, "124,000", 80_000.0, market=market)
        r.authored_date = "2024-09-17"
        assert rescaled(r, prices, raw, monkeypatch).target_price == 195_000.0


def test_a_report_printed_on_todays_basis_is_left_alone(monkeypatch):
    r = rescaled(targeted("2023-02-13", 125_000.0, "95,000원", 95_000.0), flat(95_000.0), flat(190_000.0)["close"], monkeypatch)
    assert r.target_price == 125_000.0


def test_a_yig_title_date_beats_the_first_date_in_the_body():
    path = Path("2025-11-10_브이티 (018290, KQ), 리들샷 (발간일 231104) YIG Research.md")
    assert dates.resolve_report_date(path, ["2023년 7월 3일 기준"], "yig", None)[0] == "2023-11-04"


def test_corrections_name_existing_reports_and_real_fields():
    import dataclasses

    names = {p.name for p in lake.SILVER_MARKDOWN.rglob("*.md")}
    fields = {f.name for f in dataclasses.fields(model.ParsedReport)}
    for name, fix in corrections.load_corrections().items():
        assert name in names, name
        assert fix["_comment"] and {k for k in fix if not k.startswith("_")} <= fields, name


def test_a_printed_price_far_from_the_shares_own_is_flagged(monkeypatch):
    # An E-mart report carrying Samsung Biologics' code.
    r = rescaled(targeted("2023-02-13", 211_000.0, "₩175,500", 819_000.0), flat(819_000.0), flat(819_000.0)["close"], monkeypatch)
    assert "printed_price_mismatch" in r.qa_flags


def test_a_sell_target_is_reached_by_falling_not_on_the_first_day():
    prices = flat(100.0, "2024-01-02", "2024-12-31").assign(open=100.0, high=101.0, low=99.0, volume=1.0)
    r = report("2024-02-01")
    r.rating, r.target_price = "Sell", 80.0
    assert score.evaluate_report(r, prices, dt.date(2024, 12, 31)).target_hit_until_latest is False
    fallen = prices.copy()
    fallen.loc["2024-06-03", "low"] = 79.0
    row = score.evaluate_report(r, fallen, dt.date(2024, 12, 31))
    assert row.target_hit_until_latest is True and row.first_target_hit_date == "2024-06-03"
