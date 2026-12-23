"""A report as it was read and as it was scored: the two rows the steps pass on, and what counts as a problem in one."""
from __future__ import annotations

from dataclasses import dataclass

BUY_RATINGS = {"buy", "strong buy", "strongbuy", "매수", "강력매수", "적극매수", "overweight"}
SELL_RATINGS = {"sell", "reduce", "underperform", "underweight", "매도"}


def classify_rating(rating: str | None) -> str:
    """등급 문자열 → "buy" | "soft_buy" | "sell"."""
    if not rating:
        return "soft_buy"
    norm = rating.strip().lower().replace(" ", "")
    if norm in BUY_RATINGS:
        return "buy"
    if norm in SELL_RATINGS:
        return "sell"
    return "soft_buy"


@dataclass
class ParsedReport:
    source_file: str
    school: str
    report_type: str  # company | sector
    ocr_recovered: bool
    report_date: str | None  # public date = max(cover_date, upload_date)
    authored_date: str | None  # cover/작성일 from document — may differ from report_date
    filename_date: str | None
    market: str | None
    company: str | None
    ticker: str | None
    exchange: str | None
    rating: str | None
    target_price: float | None
    target_price_raw: str | None
    report_current_price: float | None
    report_current_price_raw: str | None
    stated_upside_pct: float | None
    parse_issue: str | None = None
    qa_flags: str | None = None
    data_issue: str | None = None


@dataclass
class PerformanceRow:
    source_file: str
    school: str
    report_type: str
    era: str  # "modern" | "archive"
    report_date: str | None  # public date = max(cover_date, upload_date)
    authored_date: str | None  # cover/작성일 from document
    filename_date: str | None
    market: str | None
    company: str | None
    ticker: str | None
    exchange: str | None
    rating: str | None
    rating_class: str  # "buy" | "soft_buy" | "sell"
    display_name: str | None
    target_price: float | None
    target_price_raw: str | None
    report_current_price: float | None
    report_current_price_raw: str | None
    stated_upside_pct: float | None
    first_trade_date: str | None
    start_close: float | None
    latest_trade_date: str | None
    latest_close: float | None
    return_latest_pct: float | None
    direction_latest: str | None
    return_30d_pct: float | None
    return_90d_pct: float | None
    return_180d_pct: float | None
    return_365d_pct: float | None
    return_ytd_pct: float | None
    benchmark_return_pct: float | None
    alpha_latest_pct: float | None
    max_high_until_latest: float | None
    max_high_return_pct: float | None
    target_hit_until_latest: bool | None
    first_target_hit_date: str | None
    days_to_target: int | None
    peak_return_24m_pct: float | None
    peak_date_24m: str | None
    age_days: int | None
    maturity: str | None
    data_issue: str | None
    parse_issue: str | None
    qa_flags: str | None
    target_seq: int | None = None
    target_seq_total: int | None = None
    source_md_url: str | None = None
    source_pdf_url: str | None = None


def add_qa_flag(r: ParsedReport, flag: str) -> None:
    flags = set((r.qa_flags or "").split(";")) - {""}
    flags.add(flag)
    r.qa_flags = ";".join(sorted(flags))


def compute_issues(r: ParsedReport) -> None:
    issues: list[str] = []
    if r.market not in {"KR", "US"}:
        issues.append("non_us_kr_or_unparsed_market")
    if not r.ticker:
        issues.append("missing_ticker")
    if not r.report_date:
        issues.append("missing_report_date")
    # soft_buy 레코드는 목표가 없어도 parse error가 아님 (Hold = no target)
    rclass = classify_rating(r.rating)
    if r.target_price is None and rclass == "buy":
        issues.append("missing_target_price")
    r.parse_issue = ";".join(issues) if issues else None
