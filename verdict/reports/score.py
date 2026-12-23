"""What the price did after a report: return, peak, days to the target, and the gap to the index."""
from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd

from verdict.reports.dates import date_from_string
from verdict.reports.model import ParsedReport, PerformanceRow, classify_rating

ERA_CUTOFF = dt.date(2019, 7, 1)  # YIG/STAR/KUVIC archives start here; earlier SMIC reports are archive-only


def compute_era(report_date: str | None, filename_date: str | None) -> str:
    """Determine era for cross-club fairness.

    "modern"  — effective date ≥ 2019-07-01 (counted in stats)
    "archive" — earlier, or no date at all (kept in dataset but excluded from stats)
    """
    effective = date_from_string(report_date) or date_from_string(filename_date)
    if effective is None:
        return "archive"
    return "modern" if effective >= ERA_CUTOFF else "archive"


def safe_pct(new: float | None, old: float | None) -> float | None:
    if new is None or old in (None, 0) or pd.isna(new) or pd.isna(old):
        return None
    return (float(new) / float(old) - 1.0) * 100.0


def compute_age_maturity(report_date: str | None, filename_date: str | None, as_of: dt.date) -> tuple[int | None, str | None]:
    """age_days와 maturity 버킷을 계산한다."""
    effective = date_from_string(report_date) or date_from_string(filename_date)
    if effective is None:
        return None, None
    age = (as_of - effective).days
    if age < 90:
        maturity = "fresh"
    elif age < 365:
        maturity = "developing"
    elif age < 3 * 365:
        maturity = "seasoned"
    else:
        maturity = "veteran"
    return age, maturity


def build_display_name(market: str | None, company: str | None, ticker: str | None) -> str | None:
    """KR: 회사명 우선, US: 티커 우선."""
    if market == "US":
        return ticker or company
    return company or ticker


MAX_START_GAP_DAYS = 14  # longest holiday run plus a short halt; beyond it the entry price is not the report's


def benchmark_for(parsed: ParsedReport, benchmarks: dict[str, pd.DataFrame]) -> pd.DataFrame | None:
    if parsed.market == "US":
        return benchmarks.get("US")
    if (parsed.exchange or "").upper() == "KOSDAQ":
        return benchmarks.get("KOSDAQ")
    return benchmarks.get("KOSPI")


def performance_bucket(ret: float | None) -> str:
    if ret is None:
        return "No quote"
    if ret >= 900:
        return "Tenbagger"
    if ret >= 300:
        return "Multibagger"
    if ret >= 100:
        return "Double"
    if ret >= 30:
        return "Winner"
    if ret >= 0:
        return "Positive"
    if ret >= -30:
        return "Drawdown"
    return "Wrecked"


class _Quotes:
    """A ticker's sorted bars as arrays, so each report window is a binary search instead of a frame filter."""
    __slots__ = ("ns", "close", "high", "low")

    def __init__(self, prices: pd.DataFrame):
        prices = prices.sort_index()
        self.ns = prices.index.asi8
        self.close = prices["close"].to_numpy(dtype=float)
        self.high = prices["high"].to_numpy(dtype=float) if "high" in prices.columns else None
        self.low = prices["low"].to_numpy(dtype=float) if "low" in prices.columns else self.close

    def left(self, day: dt.date) -> int:  # first bar on or after day
        return int(np.searchsorted(self.ns, pd.Timestamp(day).value, "left"))

    def right(self, day: dt.date) -> int:  # one past the last bar on or before day
        return int(np.searchsorted(self.ns, pd.Timestamp(day).value, "right"))

    def date(self, i: int) -> dt.date:
        return pd.Timestamp(self.ns[i]).date()


_QUOTES: dict[int, tuple[pd.DataFrame, _Quotes]] = {}


def _quotes(prices: pd.DataFrame) -> _Quotes:
    held = _QUOTES.get(id(prices))
    if held is None or held[0] is not prices:
        held = _QUOTES[id(prices)] = (prices, _Quotes(prices))
    return held[1]


def _peak(values: np.ndarray) -> tuple[float, int] | None:
    """Highest value and its first position, skipping gaps (pandas max/idxmax)."""
    if not len(values) or np.isnan(values).all():
        return None
    i = int(np.nanargmax(values))
    return float(values[i]), i


def evaluate_report(parsed: ParsedReport, prices: pd.DataFrame, as_of: dt.date, benchmarks: dict[str, pd.DataFrame] | None = None) -> PerformanceRow:
    age_days, maturity = compute_age_maturity(parsed.report_date, parsed.filename_date, as_of)
    display_name = build_display_name(parsed.market, parsed.company, parsed.ticker)
    rating_class = classify_rating(parsed.rating)

    data_issue = None
    # Preserve correction-supplied data_issue (e.g. "delisted") — skip price fetch entirely.
    if parsed.data_issue:
        return empty_performance(parsed, parsed.data_issue, age_days, maturity, display_name, rating_class)
    report_dt = date_from_string(parsed.report_date)
    if report_dt is None:
        data_issue = "missing_report_date"
        return empty_performance(parsed, data_issue, age_days, maturity, display_name, rating_class)
    if prices.empty:
        return empty_performance(parsed, "missing_market_prices", age_days, maturity, display_name, rating_class)

    q = _quotes(prices)
    first = q.left(report_dt)
    if first == len(q.ns):
        return empty_performance(parsed, "no_price_on_or_after_report_date", age_days, maturity, display_name, rating_class)
    start_date = q.date(first)
    if (start_date - report_dt).days > MAX_START_GAP_DAYS:
        return empty_performance(parsed, "no_price_on_or_after_report_date", age_days, maturity, display_name, rating_class)
    start_close = float(q.close[first])
    last = q.right(as_of) - 1
    if last < 0:
        raise IndexError("no bar on or before as_of")
    latest_date = q.date(last)
    latest_close = float(q.close[last])

    returns: dict[int, float | None] = {}
    for days in (30, 90, 180, 365):
        horizon_end = q.right(report_dt + dt.timedelta(days=days)) - 1
        matured = report_dt + dt.timedelta(days=days) <= latest_date
        returns[days] = safe_pct(float(q.close[horizon_end]), start_close) if matured and horizon_end >= first else None

    # YTD: 전년도 마지막 종가 → 최신 종가 (종목 자체의 연초 이후 수익률)
    prior_year_end = q.left(dt.date(as_of.year, 1, 1)) - 1
    return_ytd = safe_pct(latest_close, float(q.close[prior_year_end])) if prior_year_end >= 0 else None

    # The bars from the first trade through as_of.
    window = q.high[first:last + 1] if q.high is not None and last >= first else None
    peak = _peak(window) if window is not None else None
    max_high = None if window is None else (peak[0] if peak else float("nan"))
    max_high_return = safe_pct(max_high, start_close)

    hit = None
    first_hit_date = None
    days_to_target = None
    if parsed.target_price is not None and max_high is not None:
        # Target hit measured from D+1 (first trading day AFTER publication date).
        # This eliminates spurious 적중 D+0: a target cannot be "hit" on the same day
        # the report is published, since the investor could not act on it yet.
        after = max(first, q.right(report_dt))
        falling = rating_class != "buy" and parsed.target_price < start_close  # a sell is right when the price falls
        reached = np.flatnonzero((q.low[after:last + 1] <= parsed.target_price) & (q.low[after:last + 1] > 0) if falling
                                 else q.high[after:last + 1] >= parsed.target_price)
        # A sell whose price was already under the target when it came out has nothing left to reach.
        hit = None if rating_class == "sell" and not falling else bool(len(reached))
        if hit:
            hit_day = q.date(after + int(reached[0]))
            first_hit_date = hit_day.isoformat()
            days_to_target = (hit_day - report_dt).days

    # 24m peak: max intraday high within 24 months after first_trade_date (or up to as_of if younger)
    peak_24m_cutoff = min(start_date + dt.timedelta(days=365 * 2), as_of)
    peak_return_24m: float | None = None
    peak_date_24m_val: str | None = None
    if q.high is not None:
        peak_24m = _peak(q.high[first:q.right(peak_24m_cutoff)])
        if peak_24m:
            peak_return_24m = safe_pct(peak_24m[0], start_close)
            peak_date_24m_val = q.date(first + peak_24m[1]).isoformat()

    latest_ret = safe_pct(latest_close, start_close)
    direction = None
    if latest_ret is not None:
        direction = "up" if latest_ret > 0 else "down" if latest_ret < 0 else "flat"

    # 같은 보유기간의 시장지수 수익률 → 초과수익(알파)
    bench_ret = None
    bench = benchmark_for(parsed, benchmarks or {})
    if bench is not None and not bench.empty:
        b_start = bench["close"].asof(pd.Timestamp(start_date))
        b_end = bench["close"].asof(pd.Timestamp(latest_date))
        bench_ret = safe_pct(b_end, b_start)
    alpha = latest_ret - bench_ret if latest_ret is not None and bench_ret is not None else None

    return PerformanceRow(
        source_file=parsed.source_file,
        school=parsed.school,
        report_type=parsed.report_type,
        era=compute_era(parsed.report_date, parsed.filename_date),
        report_date=parsed.report_date,
        authored_date=parsed.authored_date,
        filename_date=parsed.filename_date,
        market=parsed.market,
        company=parsed.company,
        ticker=parsed.ticker,
        exchange=parsed.exchange,
        rating=parsed.rating,
        rating_class=rating_class,
        display_name=display_name,
        target_price=parsed.target_price,
        target_price_raw=parsed.target_price_raw,
        report_current_price=parsed.report_current_price,
        report_current_price_raw=parsed.report_current_price_raw,
        stated_upside_pct=parsed.stated_upside_pct,
        first_trade_date=start_date.isoformat(),
        start_close=start_close,
        latest_trade_date=latest_date.isoformat(),
        latest_close=latest_close,
        return_latest_pct=latest_ret,
        direction_latest=direction,
        return_30d_pct=returns[30],
        return_90d_pct=returns[90],
        return_180d_pct=returns[180],
        return_365d_pct=returns[365],
        return_ytd_pct=return_ytd,
        benchmark_return_pct=bench_ret,
        alpha_latest_pct=alpha,
        max_high_until_latest=max_high,
        max_high_return_pct=max_high_return,
        target_hit_until_latest=hit,
        first_target_hit_date=first_hit_date,
        days_to_target=days_to_target,
        peak_return_24m_pct=peak_return_24m,
        peak_date_24m=peak_date_24m_val,
        age_days=age_days,
        maturity=maturity,
        data_issue=data_issue,
        parse_issue=parsed.parse_issue,
        qa_flags=parsed.qa_flags,
    )


def empty_performance(parsed: ParsedReport, data_issue: str, age_days: int | None = None, maturity: str | None = None, display_name: str | None = None, rating_class: str | None = None) -> PerformanceRow:
    if age_days is None:
        age_days, maturity = compute_age_maturity(parsed.report_date, parsed.filename_date, dt.date.today())
    if display_name is None:
        display_name = build_display_name(parsed.market, parsed.company, parsed.ticker)
    if rating_class is None:
        rating_class = classify_rating(parsed.rating)
    return PerformanceRow(
        source_file=parsed.source_file,
        school=parsed.school,
        report_type=parsed.report_type,
        era=compute_era(parsed.report_date, parsed.filename_date),
        report_date=parsed.report_date,
        authored_date=parsed.authored_date,
        filename_date=parsed.filename_date,
        market=parsed.market,
        company=parsed.company,
        ticker=parsed.ticker,
        exchange=parsed.exchange,
        rating=parsed.rating,
        rating_class=rating_class,
        display_name=display_name,
        target_price=parsed.target_price,
        target_price_raw=parsed.target_price_raw,
        report_current_price=parsed.report_current_price,
        report_current_price_raw=parsed.report_current_price_raw,
        stated_upside_pct=parsed.stated_upside_pct,
        first_trade_date=None,
        start_close=None,
        latest_trade_date=None,
        latest_close=None,
        return_latest_pct=None,
        direction_latest=None,
        return_30d_pct=None,
        return_90d_pct=None,
        return_180d_pct=None,
        return_365d_pct=None,
        return_ytd_pct=None,
        benchmark_return_pct=None,
        alpha_latest_pct=None,
        max_high_until_latest=None,
        max_high_return_pct=None,
        target_hit_until_latest=None,
        first_target_hit_date=None,
        days_to_target=None,
        peak_return_24m_pct=None,
        peak_date_24m=None,
        age_days=age_days,
        maturity=maturity,
        data_issue=data_issue,
        parse_issue=parsed.parse_issue,
        qa_flags=parsed.qa_flags,
    )


def compute_target_sequences(rows: list["PerformanceRow"]) -> None:
    """(school, ticker) 단위로 report_date 순서로 1-based target_seq를 부여한다.

    ticker가 None인 레코드는 seq=None으로 남긴다.
    """
    # group by (school, ticker), sort by report_date
    groups: dict[tuple[str, str], list["PerformanceRow"]] = {}
    for row in rows:
        if not row.ticker:
            continue
        key = (row.school, row.ticker)
        groups.setdefault(key, []).append(row)
    for key, group in groups.items():
        group.sort(key=lambda r: (r.report_date or "9999-99-99"))
        total = len(group)
        for i, row in enumerate(group):
            row.target_seq = i + 1
            row.target_seq_total = total
