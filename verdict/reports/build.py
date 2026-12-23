"""The reports step: read every transcript, settle what it says, score it on stored prices, write the files.

    uv run va refresh --from reports --to reports
    uv run python -m verdict.reports.build --cached-prices-only --as-of 2026-10-30
    uv run python -m verdict.reports.build --parse-only    # what is read, without prices

`--fetch-prices-only` is the price step: the same share list, only its prices are brought up to date.
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
from collections import Counter
from pathlib import Path

import pandas as pd

from verdict import lake
from verdict.collect.manifest import SCHOOLS
from verdict.portfolio.universe import index_members, recommended_shares, recorded_shares
from verdict.prices import marcap
from verdict.prices.clock import closed_bar_end
from verdict.prices.fetch import fetch_prices_cached, prefetch_us_prices
from verdict.prices.indices import load_kosdaq, load_kospi, load_sp500
from verdict.prices.store import flush_bronze, read_price_csv, save_price_frames
from verdict.reports.corrections import apply_corrections, dedup_reports, load_corrections
from verdict.reports.dataset import write_csv, write_web_json
from verdict.reports.dates import date_from_string, guard_implausible_dates
from verdict.reports.model import ParsedReport, PerformanceRow, add_qa_flag
from verdict.reports.parse import load_hints, parse_all
from verdict.reports.score import compute_target_sequences, evaluate_report, performance_bucket
from verdict.reports.targets import apply_market_prices_to_parsed, apply_target_sanity, rescale_targets
from verdict.reports.tickers import EXCLUDED_DELISTED_TICKERS, canonicalize_kr_names, resolve_missing_tickers

INDICATOR_WARMUP_DAYS = 400  # ~275 sessions before the first report
Share = tuple[str, str]  # market, ticker


def transcripts(folder: Path, schools: list[str]) -> list[tuple[Path, str]]:
    """Every transcript and its club. SMIC's lie in the folder itself, the others' in one of their own."""
    found = [(path, "smic") for path in sorted(folder.glob("*.md"))]
    for school in SCHOOLS:
        found += [(path, school) for path in sorted((folder / school).glob("*.md"))]
    return [(path, school) for path, school in found if school in schools]


def read_reports(folder: Path, schools: list[str], as_of: dt.date, *, lookup: bool) -> tuple[list[ParsedReport], dict[str, dict]]:
    """Every report as read, then with what people corrected, its code and official name, and a date that can be true."""
    hints = load_hints()
    reports = parse_all(transcripts(folder, schools), hints)
    apply_corrections(reports, load_corrections())
    resolve_missing_tickers(reports)
    canonicalize_kr_names(reports, lookup=lookup)
    for r in reports:  # the backtest and the site rely on ISO dates
        normalized = date_from_string(r.report_date)
        r.report_date = normalized.isoformat() if normalized else None
    guard_implausible_dates(reports, as_of)
    for r in reports:
        # 티커가 끝내 없으면 산업/전략 리포트로 분류 (목표가 채점 대상 아님)
        r.report_type = "company" if r.ticker else "sector"
        # STAR: 표지 날짜와 업로드일이 크게 어긋나면 발간일 신뢰도 플래그
        if r.school == "star" and r.report_date:
            hint_date = (hints.get(Path(r.source_file).stem) or {}).get("published_hint")
            parsed_date = date_from_string(r.authored_date) if r.authored_date else None
            uploaded = date_from_string(hint_date) if hint_date else None
            if parsed_date and uploaded and abs((parsed_date - uploaded).days) > 90:
                add_qa_flag(r, "report_date_far_from_upload")
    return reports, hints


def first_day(reports: list[ParsedReport], as_of: dt.date) -> dt.date:
    """The earliest report's day, or the start of this year if that is earlier: YTD needs the prior year end."""
    new_year = dt.date(as_of.year, 1, 1)
    return min([new_year, *(day for r in reports if (day := date_from_string(r.report_date)))])


def share_prices(wanted: dict[Share, list[ParsedReport]], as_of: dt.date, *, cached_only: bool, sleep: float) -> dict[Share, pd.DataFrame]:
    """Prices of every share from before its first report, topped up unless `cached_only`; empty where the source fails."""
    # The backtest needs ATR(63)/MA200 to exist on the first entry day, otherwise every early position silently
    # falls back to a fixed -25% stop.
    starts = {share: first_day(reports, as_of) - dt.timedelta(days=INDICATOR_WARMUP_DAYS) for share, reports in wanted.items()}
    if not cached_only:
        prefetch_us_prices({ticker: start for (market, ticker), start in starts.items() if market == "US"}, as_of)
        marcap.load_recent([ticker for market, ticker in wanted if market == "KR"], closed_bar_end("KR", as_of))
    prices = {}
    for i, ((market, ticker), start) in enumerate(starts.items(), 1):
        try:
            prices[market, ticker] = fetch_prices_cached(market, ticker, start, as_of, sleep, **({"cache_only": True} if cached_only else {}))
        except Exception as exc:  # keep batch generation usable even when a single quote source fails
            if cached_only:
                raise
            print(f"market-data error {market} {ticker}: {exc}", file=sys.stderr)
            prices[market, ticker] = pd.DataFrame()
        if i % 50 == 0:
            print(f"  prices {i}/{len(wanted)}", flush=True)
    return prices


def index_prices(as_of: dt.date, *, cached_only: bool) -> dict[str, pd.DataFrame]:
    """The indices reports are measured against. A report whose index is missing is scored without its gap to it."""
    out = {}
    for name, load in (("KOSPI", load_kospi), ("KOSDAQ", load_kosdaq), ("US", load_sp500)):
        try:
            closes = read_price_csv(lake.SILVER_PRICES / f"IDX_{name}.csv")["close"] if cached_only else load()
            out[name] = closes.loc[: pd.Timestamp(as_of)].to_frame()
        except Exception as exc:  # noqa: BLE001
            print(f"index error {name}: {exc}", file=sys.stderr)
            out[name] = pd.DataFrame()
    return out


def print_parsed(reports: list[ParsedReport]) -> None:
    by_school: dict[str, list[ParsedReport]] = {}
    for r in reports:
        by_school.setdefault(r.school, []).append(r)
    for school, items in sorted(by_school.items()):
        with_target = sum(1 for r in items if r.target_price is not None)
        with_ticker = sum(1 for r in items if r.ticker)
        with_date = sum(1 for r in items if r.report_date)
        print(f"{school}: {len(items)} reports · ticker {with_ticker} · date {with_date} · target {with_target}")


def print_scored(rows: list[PerformanceRow], company: list[ParsedReport]) -> None:
    """What to look at after a change to the parser: a jump in any of these is a misreading."""
    classes = Counter(row.rating_class for row in rows)
    print(f"rating_class distribution: buy={classes['buy']} soft_buy={classes['soft_buy']} sell={classes['sell']}")

    def flagged(flag: str) -> int:
        return sum(1 for r in company if r.qa_flags and flag in r.qa_flags)

    print(f"target_sanity: suspect={flagged('target_price_suspect')} swapped={flagged('target_swapped_from_raw')} "
          f"split_adjusted={flagged('target_split_adjusted')} days_to_target_zero={sum(1 for row in rows if row.days_to_target == 0)}")
    peaks = Counter(performance_bucket(row.peak_return_24m_pct) for row in rows)
    print("bucket_peak distribution: " + " ".join(f"{k}={v}" for k, v in sorted(peaks.items())))


def main() -> int:
    parser = argparse.ArgumentParser(description="Build point-in-time report target and price-performance dataset from converted Markdown equity reports.")
    parser.add_argument("--markdown-dir", default=lake.rel(lake.SILVER_MARKDOWN))
    parser.add_argument("--output", default=lake.rel(lake.GOLD_REPORT_PERFORMANCE))
    parser.add_argument("--parsed-output", default=lake.rel(lake.SILVER_REPORT_PARSED))
    parser.add_argument("--issues-output", default=lake.rel(lake.SILVER_REPORT_ISSUES))
    parser.add_argument("--web-output", default=lake.rel(lake.GOLD_REPORT_DATASET))
    parser.add_argument("--as-of", default=dt.date.today().isoformat())
    parser.add_argument("--markets", nargs="+", default=["KR", "US"], choices=["KR", "US"])
    parser.add_argument("--schools", nargs="+", default=list(SCHOOLS), choices=list(SCHOOLS))
    parser.add_argument("--parse-only", action="store_true", help="시세 조회 없이 파싱 결과만 출력 (검증용)")
    parser.add_argument("--cached-prices-only", action="store_true", help="이미 수집한 시세로만 재생성 (손상 캐시는 실패, 없는 시세는 No quote)")
    parser.add_argument("--fetch-prices-only", action="store_true",
                        help="시세 배치: 종목·지수 시세와 새 KRX 종목명만 받아 두고 채점은 하지 않는다")
    parser.add_argument("--sleep", type=float, default=0.05, help="Seconds to sleep between market-data calls.")
    args = parser.parse_args()
    as_of = dt.date.fromisoformat(args.as_of)

    everything, hints = read_reports(Path(args.markdown_dir), args.schools, as_of, lookup=not args.cached_prices_only)
    parsed_all = [r for r in everything if (r.ticker or "").upper() not in EXCLUDED_DELISTED_TICKERS]
    deduped = dedup_reports(parsed_all)
    if len(deduped) < len(parsed_all):
        print(f"deduped {len(parsed_all) - len(deduped)} duplicate reports")
    write_csv(Path(args.parsed_output), parsed_all)
    write_csv(Path(args.issues_output), [r for r in parsed_all if r.parse_issue])
    if args.parse_only:
        print_parsed(deduped)
        return 0

    # Reports on an industry or a strategy have no share to score; only their number is kept.
    included = [r for r in deduped if r.market in args.markets or r.report_type == "sector"]
    company = [r for r in included if r.report_type == "company"]
    sectors = len(included) - len(company)
    print(f"excluded sector/thematic reports: {sectors}")

    wanted: dict[Share, list[ParsedReport]] = {}
    for r in company:
        if r.ticker and r.report_date:
            wanted.setdefault((r.market or "", r.ticker), []).append(r)
    for share in sorted(recorded_shares() | recommended_shares() | (index_members() if args.fetch_prices_only else set())):
        wanted.setdefault(share, [])
    if args.fetch_prices_only:  # indices before the Korean batch, whose ~700 requests can use up Yahoo's allowance
        index_prices(as_of, cached_only=False)
    prices = share_prices(wanted, as_of, cached_only=args.cached_prices_only, sleep=args.sleep)
    if args.fetch_prices_only:
        print(f"price batch: {len(wanted)} tickers and 3 indices current through {as_of}")
        return 0

    apply_market_prices_to_parsed(company, prices)
    apply_target_sanity(company, rescale_targets(company, prices))
    benchmarks = index_prices(as_of, cached_only=args.cached_prices_only)
    rows = [evaluate_report(r, prices.get((r.market or "", r.ticker or ""), pd.DataFrame()), as_of, benchmarks) for r in company]
    rows.sort(key=lambda x: (x.report_date or "9999-99-99", x.market or "", x.ticker or "", x.source_file))
    compute_target_sequences(rows)
    write_csv(Path(args.output), rows)
    write_web_json(Path(args.web_output), rows, as_of, sectors, hints)

    print(f"parsed_reports={len(parsed_all)} included_us_kr={len(included)} company_rows={len(rows)} "
          f"priced_rows={sum(1 for row in rows if not row.data_issue)} as_of={as_of}")
    print_scored(rows, company)
    print(f"report_date_implausible nulled: {sum(1 for r in everything if r.qa_flags and 'report_date_implausible' in r.qa_flags)}")
    for path in (args.output, args.parsed_output, args.issues_output, args.web_output):
        print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    status = main()
    save_price_frames()
    flush_bronze()  # a failed bronze write must fail the run; atexit cannot change the exit code
    raise SystemExit(status)
