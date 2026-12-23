"""The backtest step: run the adopted strategies on the clubs' buy reports, pick the headline, write what the site shows.

Writes data/gold/strategy/{backtest.json, nav.json, trades/}, then lets the model book (portfolio/book.py) and the funded
account (portfolio/account/) record their evening.

    uv run va refresh --from backtest --to backtest
    uv run python -m verdict.backtest.run --retune   # search W's settings again and recompute S's weights
"""
from __future__ import annotations

import datetime as dt
import functools
import json
import sys
from collections.abc import Callable
from pathlib import Path

import pandas as pd

from verdict import lake
from verdict.backtest import chandelier, costs, msharpe
from verdict.backtest.accounting import build_ticker_reports, round_to_tick
from verdict.backtest.chandelier import chandelier_params
from verdict.backtest.compare import compute_all_weather, load_benchmarks, load_dca_benchmarks, load_total_return_benchmarks
from verdict.backtest.config import (
    ATR_PERIOD, CASH_YIELD_ANNUAL, IS_END, MAX_POSITIONS, OOS_START, POSITION_WEIGHT, SIM_START, UNIVERSE_START,
)
from verdict.backtest.frames import frame_dates, load_prices
from verdict.backtest.headline import LEAD, choose_headline
from verdict.backtest.inputs import buy_reports, dated_reports, stored_prices
from verdict.backtest.metrics import compute_dsr_stats, compute_extension, compute_walkforward
from verdict.backtest.msharpe import run_portfolio_opt
from verdict.backtest.parking import run_parking_core_chandelier
from verdict.backtest.reporting import build_multi_strategy_summary, export_trades_csv
from verdict.backtest.today import compute_today_signals
from verdict.backtest.wealth import compute_wealth_simulation_multi, daily_values, in_sample_ratios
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


def at_every_cost(base: dict[str, dict], again: Callable[[], tuple[dict[str, dict], dict]]) -> list[dict]:
    """The same strategies at every slippage assumption. Selection, trades and signals use the base case only."""
    out = []
    for friction in costs.FRICTIONS:
        case = costs.case(friction)
        if case == costs.BASE:
            runs = base
        else:
            print(f"\n── Again with slippage and commission of {friction:.2%} each way ──", flush=True)
            with costs.using(case):
                runs, _ = again()
        out.append({"friction": friction, "buy": case.buy, "sell": case.sell, "base": case == costs.BASE,
                    "strategies": {k: {"cagr_pct": r["metrics"]["cagr_pct"], "mdd_pct": r["metrics"]["mdd_pct"],
                                       "is_sharpe": r["in_sample"].get("sharpe"),
                                       "oos_sharpe": r["out_of_sample"].get("sharpe")} for k, r in runs.items()}})
    return out


def savings_ratios(results: dict[str, dict], kospi: pd.Series, all_weather: pd.Series, start: dt.date, end: dt.date) -> dict[str, dict]:
    """What the monthly savings plan ends with in each strategy, over what it ends with in KOSPI and in the parking mix."""
    def over(mine: float, theirs: float | None) -> float | None:
        return round(mine / theirs, 3) if theirs and theirs > 0 else None

    out = {}
    for key, r in results.items():
        plan = compute_wealth_simulation_multi(r["nav_df"], {"KOSPI": kospi, "AllWeather": all_weather}, start, end)
        final, finals = plan["final_strategy_value"], plan["final_benchmark_values"]
        in_sample = in_sample_ratios(r["nav_df"], kospi, all_weather)
        out[key] = {"full_ratio": over(final, finals.get("KOSPI", 1)), "aw_ratio": over(final, finals.get("AllWeather", 1)),
                    "is_ratio": in_sample["kospi"], "aw_is_ratio": in_sample["allweather"]}
    return out


def verdicts_on(results: dict[str, dict], headline_key: str, ratios: dict[str, dict]) -> dict[str, dict[str, str]]:
    def shown(v) -> str:
        return "—" if v is None else f"{v}"

    out = {}
    for key, r in results.items():
        numbers = (f"IS {shown(r['in_sample'].get('sharpe'))} · OOS {shown(r['out_of_sample'].get('sharpe'))} · "
                   f"vs KOSPI DCA {shown(ratios[key]['full_ratio'])}x")
        if key == headline_key:
            out[key] = {"verdict": "SOTA", "verdict_reason": f"대표 전략 (다른 전략의 IS 샤프가 {LEAD} 이상 높아지면 교체) — {numbers}"}
        else:
            out[key] = {"verdict": "채택", "verdict_reason": f"비교 세트 — {numbers}"}
    return out


def position_rows(positions: dict[str, dict], prices: dict[str, pd.DataFrame], last_day: dt.date) -> list[dict]:
    rows = []
    for ticker, p in positions.items():
        market, stop, last_close = p.get("market", "KR"), p.get("stop") or 0, float(p.get("last_close", p.get("entry_price", 0)))
        entered = p.get("entry_date", "")
        frame = prices.get(ticker)
        rows.append({
            "ticker": ticker,
            "market": market,
            "display_name": p.get("display_name", ticker),
            "entry_date": entered.isoformat() if hasattr(entered, "isoformat") else str(entered),
            "entry": round(float(p.get("entry_price", 0)), 4),
            "last_close": round(last_close, 4),
            "stop": round_to_tick(float(stop), market) if stop else 0,
            "return_pct": round((p["shares"] * last_close / float(p.get("cost", 1)) - 1) * 100, 2),
            "source": p.get("source", ""),
            "n_clubs": p.get("n_clubs", 1),
            "extension": compute_extension(frame, last_day) if frame is not None else None,
            "entry_reason": p.get("entry_reason", ""),
        })
    return rows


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
    # Comparisons against buying the index use total-return series; signals and parking use the price indices.
    kospi_tr, _, _ = load_total_return_benchmarks()
    all_weather = compute_all_weather(kospi, sp500, nasdaq, gld, start, end)

    print("\n── Running strategies ──", flush=True)
    run = functools.partial(run_strategies, prices, reports, calendar, ticker_reports, all_weather)
    results, tuned = run()
    policy = policy_of(tuned)
    cost_cases = at_every_cost(results, run)
    ratios = savings_ratios(results, kospi_tr, all_weather, start, end)

    # Out-of-sample and full-period values only describe: earlier research saw them, so they are no untouched holdout.
    headline_key = choose_headline(results)
    headline = results[headline_key]
    print(f"\nHeadline: {headline_key}  IS sharpe={headline['in_sample'].get('sharpe')}  "
          f"OOS sharpe={headline['out_of_sample'].get('sharpe')}", flush=True)
    verdicts = verdicts_on(results, headline_key, ratios)

    print("\nComputing wealth simulations...", flush=True)
    headline_nav: pd.Series = headline["nav_df"]
    assert headline_nav.index[0].date() >= SIM_START
    savings_benchmarks = load_dca_benchmarks(headline_nav.index)
    wealth = {key: compute_wealth_simulation_multi(r["nav_df"], savings_benchmarks, start, end) for key, r in results.items()}
    print(f"  Strategy final: {wealth[headline_key]['final_strategy_value']:,}원", flush=True)
    lake.GOLD_NAV.write_text(json.dumps(daily_values({k: r["nav_df"] for k, r in results.items()}, savings_benchmarks)), encoding="utf-8")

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

    print("\nComputing DSR (multiple-testing deflation) + walk-forward windows...", flush=True)
    retired = json.loads(RETIRED_TRIALS_PATH.read_text(encoding="utf-8"))["daily_sharpe"]
    dsr_stats = compute_dsr_stats(results, retired=retired)
    walkforward = compute_walkforward(results, kospi_tr)
    deflated = dsr_stats.get(headline_key, {})
    print(f"  trials N={deflated.get('n_trials')}  SR0(ann)={deflated.get('sr0_annualized')}  "
          f"headline DSR={deflated.get('dsr')}", flush=True)

    payload = {
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "params": {
            "universe_start": UNIVERSE_START.isoformat(),
            "sim_start": SIM_START.isoformat(),
            "is_period": f"{SIM_START.isoformat()} ~ {IS_END.isoformat()}",
            "oos_period": f"{OOS_START.isoformat()} ~ present",
            "atr_period": ATR_PERIOD,
            "max_positions": MAX_POSITIONS,
            "position_weight": POSITION_WEIGHT,
            "headline_strategy": headline_key,
            "headline_key": headline_key,
            "anti_overfit_note": "S는 문헌 표준값 고정. W의 샹들리에 값은 인샘플 2-폴드로 한 번 고른 값(optuna_chandelier). 주변 값 시험은 parameters.json.",
        },
        "metrics": headline["metrics"],
        "in_sample": headline.get("in_sample", {}),
        "out_of_sample": headline.get("out_of_sample", {}),
        "yearly": headline["yearly"],
        "multi_strategy": {
            "strategies": build_multi_strategy_summary(results, kospi_dca_ratios=ratios, verdicts=verdicts,
                                                       dsr_stats=dsr_stats, walkforward=walkforward),
            "headline_key": headline_key,
            "verdict_rules": (
                "SOTA = 타이브레이크(IS 샤프 → OOS 샤프 → 전체 기간 부의 비율 vs KOSPI DCA) 1위. "
                f"채택 = 나머지 비교 세트. 미작동·낙폭 과대·비용 사망·벤치마크 하회로 기각된 {len(retired)}개 변형은 "
                "더 계산하지 않지만 다중검정 보정의 시도 수에는 남는다. "
                "판정과 사유는 매 백테스트 실행 시 실제 수치에서 생성 — 프런트엔드 하드코딩 없음."
            ),
            "strategy_wealth_sims": {key: {"series": w["series"]} for key, w in wealth.items()},
            "dsr_note": (
                f"Deflated Sharpe Ratio (Bailey & López de Prado 2014). N={deflated.get('n_trials')}개 변형을 "
                "같은 데이터에서 시도해 최고를 골랐으므로, 무정보 시도에서 기대되는 최대 샤프 "
                f"SR0(연환산 {deflated.get('sr0_annualized')})를 차감해 평가. 은퇴한 변형은 "
                "은퇴 시점 샤프로 계산에 남는다. DSR = P(진짜 샤프 > SR0), "
                "왜도·첨도 보정 포함. DSR ≥ 0.95면 선택 편향을 감안해도 유의. "
                "PSR = P(진짜 샤프 > 0), 단일 전략 기준."
            ),
            "walkforward_by_strategy": {key: v["windows"] for key, v in walkforward.items()},
            "yearly_by_strategy": {key: r["yearly"] for key, r in results.items()},
        },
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
        "wealth_sim": wealth[headline_key],
        "open_positions": position_rows(positions, prices, end),
        "signals": today,
        "cost_model": {
            "sell_tax": costs.SELL_TAX,
            "cases": cost_cases,
            "cash_yield_annual_pct": round(CASH_YIELD_ANNUAL * 100, 1),
            "cash_yield_note": (
                "모든 전략의 유휴 현금에 연 3.0% 일복리 — (1.03)^(1/252)−1/거래일 — 적용. "
                "근거: 2020-26 한국 MMF/단기채 ETF 평균 수익률 프록시 (고정 가정, 공시)."
            ),
        },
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
