"""The backtest step: run the adopted strategies on the clubs' buy reports, pick the headline, write what the site shows.

Writes data/gold/strategy/{backtest.json, nav.json, trades/}, then lets the model book (portfolio/book.py) and the funded
account (portfolio/account/) record their evening.

    uv run va refresh --from backtest --to backtest
    uv run python -m verdict.backtest.run --retune   # search W's settings again and recompute S's weights
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

import pandas as pd

from verdict import lake
from verdict.backtest import chandelier, msharpe
from verdict.backtest.accounting import build_ticker_reports
from verdict.backtest.chandelier import chandelier_params
from verdict.backtest.compare import compute_all_weather, load_benchmarks, load_rivals
from verdict.backtest.config import MAX_POSITIONS, SIM_START
from verdict.backtest.frames import frame_dates, load_prices
from verdict.backtest.headline import choose_headline
from verdict.backtest.inputs import buy_reports, dated_reports, stored_prices
from verdict.backtest.metrics import compute_dsr_stats
from verdict.backtest.msharpe import run_portfolio_opt
from verdict.backtest.parking import run_parking_core_chandelier
from verdict.backtest.reporting import daily_values, export_trades_csv, summary
from verdict.backtest.today import compute_today_signals
from verdict.portfolio import book
from verdict.portfolio.account.capture import capture
from verdict.portfolio.universe import recorded_shares
from verdict.prices.store import flush_bronze

RETIRED_TRIALS_PATH = Path(__file__).with_name("retired_trials.json")

Reports = list[tuple[dt.date, str, str, int]]  # what inputs.dated_reports returns


def run_strategies(prices: dict[str, pd.DataFrame], reports: Reports, calendar: list[dt.date], ticker_reports: dict[str, list[dict]],
                   all_weather: pd.Series) -> tuple[dict[str, dict], dict]:
    """The adopted strategies, and how W's settings were chosen. All use the same reports, costs and position sizes; the
    parameters are literature defaults except W's, chosen once in sample and committed (chandelier_params.json). Every
    other variant ever tested is in retired_trials.json and still counts in the DSR."""
    def report(r: dict) -> dict:
        print(f"   IS sharpe={r['in_sample'].get('sharpe')}  OOS sharpe={r['out_of_sample'].get('sharpe')}", flush=True)
        return r

    common = dict(ticker_reports=ticker_reports, record_full_trades=True)
    weights = msharpe.saved_weights(fresh=chandelier.FORCE_RETUNE)
    print("S. max-Sharpe 포트폴리오 최적화...", flush=True)
    s = report(run_portfolio_opt(prices, reports, calendar, label="S_msharpe", variant="msharpe", weights_memo=weights, **common))
    msharpe.save_weights(weights)

    tuned = chandelier_params(prices, reports, calendar, ticker_reports=ticker_reports)
    print("W. 올웨더-샹들리에 (idle cash → 올웨더 파킹)...", flush=True)
    w = report(run_parking_core_chandelier(prices, reports, calendar, label="W_allweather_chandelier", parking=all_weather,
                                           **policy_of(tuned), regime_aware=False, parking_name="올웨더", **common))
    return {"S_msharpe": s, "W_allweather_chandelier": w}, tuned


def policy_of(tuned: dict) -> dict:
    best = tuned["best_params"]
    return {"atr_period": int(best["atr_period"]), "atr_mult": float(best["atr_mult"]), "max_positions": int(best["max_positions"])}


def record_evening(payload: dict, headline: dict, prices: dict[str, pd.DataFrame], calendar: list[dt.date], *, core: dict[str, pd.Series],
                   reports: Reports, ticker_reports: dict[str, list[dict]], policy: dict) -> None:
    """The model book follows the headline, the funded account its own mandate. If one fails, yesterday's file stays,
    site/export.py marks the book stale and ops/health.py warns; the research result still publishes."""
    try:
        book.write(payload, headline, prices=prices, calendar=calendar)
    except Exception as exc:
        print(f"::error::model book not updated: {type(exc).__name__}: {exc}", flush=True)
    try:
        account_prices = dict(prices)
        for market, ticker in sorted(recorded_shares()):
            if ticker not in prices and (frame := load_prices(ticker, market)) is not None:
                account_prices[ticker] = frame
        capture(as_of=calendar[-1].isoformat(), positions=headline.get("open_positions", {}), prices=account_prices, core=core,
                reports=reports, ticker_reports=ticker_reports, policy=policy)
    except Exception as exc:
        print(f"::error::funded account not updated: {type(exc).__name__}: {exc}", flush=True)


def main() -> int:
    if "--retune" in sys.argv[1:]:
        chandelier.FORCE_RETUNE = True
        print("[--retune] chandelier search and optimiser weights recomputed", flush=True)

    print("Loading report data...", flush=True)
    perf = buy_reports()
    print(f"  {len(perf)} buy reports: {(perf['market'] == 'KR').sum()} KR + {(perf['market'] == 'US').sum()} US  "
          f"({perf.report_date.min()} to {perf.report_date.max()})", flush=True)
    ticker_reports = build_ticker_reports(perf)

    print("Loading stock prices...", flush=True)
    prices = stored_prices(perf)
    reports = dated_reports(perf, prices)
    print(f"  {len(reports)} reports with price data, "
          f"{len({r[1] for r in reports if r[1][0].isdigit()})} KR tickers + "
          f"{len({r[1] for r in reports if not r[1][0].isdigit()})} US tickers", flush=True)
    consensus = [r for r in reports if r[3] >= 2]
    print(f"  {len(consensus)} consensus (≥2 clubs) reports, {len({r[1] for r in consensus})} tickers", flush=True)

    calendar = [d for d in sorted({d for df in prices.values() for d in frame_dates(df)}) if d >= SIM_START]
    if not calendar:
        print("ERROR: no calendar dates after SIM_START", flush=True)
        return 1
    start, end = calendar[0], calendar[-1]
    print(f"  Calendar (clipped): {start} to {end}", flush=True)
    print(f"  Total signal reports (all clubs): {len(reports)}", flush=True)
    print(f"  Consensus (≥2 clubs) subset: {len(consensus)} reports", flush=True)

    print("Loading benchmarks...", flush=True)
    kospi, sp500, nasdaq, gld, _ = load_benchmarks()
    all_weather = compute_all_weather(kospi, sp500, nasdaq, gld, start, end)

    print("\n── Running strategies ──", flush=True)
    results, tuned = run_strategies(prices, reports, calendar, ticker_reports, all_weather)
    policy = policy_of(tuned)

    # Out-of-sample and full-period values only describe: earlier research saw them, so they are no untouched holdout.
    headline_key = choose_headline(results)
    headline = results[headline_key]
    print(f"\nHeadline: {headline_key}  IS sharpe={headline['in_sample'].get('sharpe')}  "
          f"OOS sharpe={headline['out_of_sample'].get('sharpe')}", flush=True)
    lake.GOLD_NAV.write_text(json.dumps(daily_values({k: r["nav_df"] for k, r in results.items()}, load_rivals(headline["nav_df"].index))), encoding="utf-8")

    print(f"\nComputing today's signals (headline: {headline_key})...", flush=True)
    positions = headline["open_positions"]
    today = compute_today_signals(
        perf, prices, ticker_reports, calendar,
        headline_open_positions=positions,
        headline_label=headline_key,
        reports=reports,
        kospi=kospi,
        regime_aware=False,
        max_positions=(policy["max_positions"] if headline_key == "W_allweather_chandelier" else MAX_POSITIONS),
    )
    print(f"  Open: {today['counts']['open']}, "
          f"Approaching stop: {today['counts']['approaching_stop']}, "
          f"Imminent buys (5td): {today['counts']['imminent_buys']}, "
          f"Watching: {today['counts']['watching']}", flush=True)

    print("\nExporting trade CSVs...", flush=True)
    for key, r in results.items():
        export_trades_csv(r.get("trades", []), lake.GOLD_STRATEGY_TRADES / f"{key}.csv")

    retired = json.loads(RETIRED_TRIALS_PATH.read_text(encoding="utf-8"))["daily_sharpe"]
    dsr_stats = compute_dsr_stats(results, retired=retired)
    deflated = dsr_stats.get(headline_key, {})
    print(f"\nDeflated Sharpe of the headline after {deflated.get('n_trials')} variants tried: {deflated.get('dsr')} "
          f"(the best of as many useless ones would show {deflated.get('sr0_annualized')} a year)", flush=True)

    payload = {
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "metrics": headline["metrics"],
        "multi_strategy": {"headline_key": headline_key, "strategies": summary(results, dsr_stats)},
        "optuna_chandelier": {
            "adopted": True,
            "best_params": tuned["best_params"],
            "fold1_sharpe": tuned.get("fold1_sharpe"),
            "fold2_sharpe": tuned.get("fold2_sharpe"),
            "tuned_on": tuned.get("tuned_on"),
            "n_trials": tuned.get("n_trials"),
            "search_space": tuned.get("search_space", {}),
            "methodology": tuned.get("methodology", ""),
        },
        "signals": today,
    }
    lake.GOLD_BACKTEST.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nWrote {lake.GOLD_BACKTEST.relative_to(lake.ROOT).as_posix()}", flush=True)

    record_evening(payload, headline, prices, calendar, core={"INDEX:KOSPI": kospi, "INDEX:SP500": sp500}, reports=reports,
                   ticker_reports=ticker_reports, policy=policy)
    return 0


if __name__ == "__main__":
    status = main()
    flush_bronze()  # a failed bronze write must fail the run; atexit cannot change the exit code
    sys.exit(status)
