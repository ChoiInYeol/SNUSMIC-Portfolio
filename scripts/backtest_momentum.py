"""Strategy backtest: runs the adopted strategies on the club buy reports, picks the headline (highest
in-sample Sharpe) and writes data/gold/strategy/backtest.json, per-strategy trade CSVs
(data/gold/strategy/trades), the SOTA model book and the paper-account capture.

Engines live in scripts/backtest/. Change history is in git and docs/CHANGELOG.md.
"""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
import json
import math
import pickle
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

# ── Package split (pure-move refactor) ───────────────────────────────────────
# Every name that used to live at backtest_momentum module level is re-exported
# here so external scripts/tests keep importing it as backtest_momentum.<name>.
from backtest import (  # noqa: F401
    config, costs, fx, warehouse, accounting, metrics, strategies, reporting,
)
import lake  # noqa: E402
from account_universe import recorded_shares  # noqa: E402
from market_calendars import next_trading_day  # noqa: E402
from backtest.config import *  # noqa: F401,F403
from backtest.fx import *  # noqa: F401,F403
from backtest.warehouse import *  # noqa: F401,F403
from backtest.accounting import *  # noqa: F401,F403
from backtest.metrics import *  # noqa: F401,F403
from backtest.strategies import *  # noqa: F401,F403
from backtest.reporting import *  # noqa: F401,F403

# Pull underscore-prefixed names too (import * skips them).
for _m in (config, fx, warehouse, accounting, metrics, strategies, reporting):
    for _k, _v in vars(_m).items():
        if _k.startswith('_') and not _k.startswith('__'):
            globals()[_k] = _v
del _m, _k, _v

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")




def point_in_time_school_counts(perf: pd.DataFrame) -> dict[tuple[str, dt.date], int]:
    """Return accumulated unique school coverage available at each report date."""
    required = {"ticker_key", "report_date", "school"}
    missing = required.difference(perf.columns)
    if missing:
        raise ValueError(f"school-count input missing columns: {sorted(missing)}")
    rows = perf[["ticker_key", "report_date", "school"]].copy()
    rows["report_date"] = pd.to_datetime(rows["report_date"]).dt.date
    counts: dict[tuple[str, dt.date], int] = {}
    for ticker, group in rows.groupby("ticker_key", sort=True):
        schools: set[str] = set()
        for report_date, day_group in group.groupby("report_date", sort=True):
            schools.update(str(school) for school in day_group["school"])
            counts[(str(ticker), report_date)] = len(schools)
    return counts

HEADLINE, LEAD = "W_allweather_chandelier", 0.05


def headline_rank(item: tuple[str, dict]) -> tuple[float, str]:
    """Deterministic IS-only headline rank; OOS flips cannot alter selection."""
    key, result = item
    value = result.get("in_sample", {}).get("sharpe")
    score = float(value) if value is not None and math.isfinite(float(value)) else float("-inf")
    return score, key


def choose_headline(results: dict[str, dict]) -> str:
    """HEADLINE stays until another's in-sample Sharpe is LEAD higher: two that are level would trade places from day to day,
    and with them the whole model portfolio."""
    best, result = max(results.items(), key=headline_rank)
    if HEADLINE not in results or best == HEADLINE:
        return best
    return best if headline_rank((best, result))[0] >= headline_rank((HEADLINE, results[HEADLINE]))[0] + LEAD else HEADLINE


def align_causal_quotes(series: pd.Series, index: pd.DatetimeIndex, name: str) -> pd.Series:
    """Carry only earlier observations; reject prices not yet observable at the start."""
    aligned = series.reindex(series.index.union(index)).ffill().reindex(index)
    if aligned.empty or not np.isfinite(aligned.to_numpy(dtype=float)).all() or (aligned <= 0).any():
        raise ValueError(f"{name}: missing finite positive point-in-time quote")
    return aligned


def _is_dca_ratios(nav: pd.Series, kospi: pd.Series, all_weather: pd.Series) -> dict[str, float | None]:
    """Compute causal DCA ratios through IS end only for selection gates."""
    nav_is = nav[nav.index.date <= IS_END]
    if len(nav_is) < 2:
        return {"kospi": None, "allweather": None}
    try:
        result = compute_wealth_simulation_multi(nav_is, {"KOSPI": kospi, "AllWeather": all_weather}, nav_is.index[0].date(), nav_is.index[-1].date())
    except (ValueError, KeyError):
        return {"kospi": None, "allweather": None}
    final = result.get("final_strategy_value")
    finals = result.get("final_benchmark_values", {})
    return {
        "kospi": round(final / finals["KOSPI"], 3) if final is not None and finals.get("KOSPI", 0) > 0 else None,
        "allweather": round(final / finals["AllWeather"], 3) if final is not None and finals.get("AllWeather", 0) > 0 else None,
    }


# ──────────────────────────────────────────────────────────────────────────────
# Benchmark computations
# ──────────────────────────────────────────────────────────────────────────────

def compute_all_weather(
    kospi: pd.Series,
    sp500: pd.Series,
    nasdaq: pd.Series,
    gld: pd.Series,
    start: dt.date,
    end: dt.date,
    usdkrw: pd.Series | None = None,
) -> pd.Series:
    idx = pd.date_range(start=pd.Timestamp(start), end=pd.Timestamp(end), freq="B")
    # FX and asset prices must already be observable, never borrowed from a future bar.
    fx_src = usdkrw if usdkrw is not None else fx._USDKRW
    if fx_src is None:
        raise ValueError("USDKRW: no point-in-time quotes for all-weather valuation")
    fx_aligned = align_causal_quotes(fx_src, idx, "USDKRW")
    k = align_causal_quotes(kospi, idx, "KOSPI")
    s = align_causal_quotes(sp500, idx, "SP500") * fx_aligned
    n = align_causal_quotes(nasdaq, idx, "NASDAQ") * fx_aligned
    g = align_causal_quotes(gld, idx, "GLD") * fx_aligned

    k = k / k.iloc[0]
    s = s / s.iloc[0]
    n = n / n.iloc[0]
    g = g / g.iloc[0]

    weights = {"k": 0.25, "s": 0.25, "n": 0.25, "g": 0.25}
    units = {name: weights[name] for name in weights}
    prices_dict = {"k": k, "s": s, "n": n, "g": g}

    nav = pd.Series(index=idx, dtype=float)
    last_rebal_quarter: tuple[int, int] | None = None

    for ts in idx:
        p = {name: float(prices_dict[name].loc[ts]) for name in units}
        current_nav = sum(units[name] * p[name] for name in units)
        q = (ts.year, (ts.month - 1) // 3)
        if last_rebal_quarter != q:
            last_rebal_quarter = q
            for name in units:
                units[name] = weights[name] * current_nav / p[name]
        nav.loc[ts] = current_nav

    return nav.dropna()




START_CAPITAL = 100_000_000  # what every engine in backtest/ starts with


def daily_values(navs: dict[str, pd.Series], benchmarks: dict[str, pd.Series]) -> dict:
    """Every strategy and index as a daily line for the strategy page. All stand at 100 the day before the first session:
    a strategy pays its first costs that day, and an index is bought at that day's close."""
    days = next(iter(navs.values())).index

    def line(series: pd.Series, base: float) -> list[float]:
        aligned = series.reindex(series.index.union(days)).ffill().reindex(days)
        return [100.0, *(round(float(v) / base * 100, 2) for v in aligned)]

    return {"dates": [f"{d:%Y-%m-%d}" for d in (days[0] - pd.Timedelta(days=1), *days)],
            "strategies": {key: line(nav, START_CAPITAL) for key, nav in navs.items()},
            "benchmarks": {key: line(series, float(series.loc[:days[0]].iloc[-1])) for key, series in benchmarks.items()}}


def compute_wealth_simulation_multi(
    strategy_nav_df: pd.Series,
    benchmarks: dict[str, pd.Series],
    backtest_start: dt.date,
    backtest_end: dt.date,
) -> dict:
    strat_daily_ret = strategy_nav_df.pct_change().fillna(0)
    all_dates = strategy_nav_df.index

    _dates_series = pd.Series(all_dates.date, index=all_dates)
    monthly_dates = set(
        _dates_series.groupby(_dates_series.index.to_period("M")).first().values
    )

    strat_wealth = float(DCA_INITIAL)
    total_contributed = float(DCA_INITIAL)
    month_idx = 0
    series: list[dict] = []

    bench_units: dict[str, float] = {}
    bench_aligned: dict[str, pd.Series] = {}
    # Positional numpy views — same aligned values as .loc[day], just O(1) access
    bench_arr: dict[str, np.ndarray] = {}
    for name, idx_series in benchmarks.items():
        aligned = idx_series.reindex(all_dates).ffill()
        if aligned.isna().any() or float(aligned.iloc[0]) <= 0:
            raise ValueError(f"benchmark {name} has no point-in-time quote for DCA start")
        bench_aligned[name] = aligned
        bench_arr[name] = aligned.to_numpy()
        bench_units[name] = DCA_INITIAL / float(aligned.iloc[0])
    strat_ret_arr = strat_daily_ret.to_numpy()

    for day_i, day in enumerate(all_dates):
        day_date = day.date()
        is_month_first = day_date in monthly_dates

        if is_month_first:
            month_idx += 1

        sr = float(strat_ret_arr[day_i])
        strat_wealth *= (1 + sr)

        # Contributions execute at the daily close after that day's return; strategy and benchmarks use same convention.
        if is_month_first and month_idx > 1:
            contribution = DCA_BASE_MONTHLY + DCA_STEP * ((month_idx - 1) // DCA_STEP_MONTHS)
            total_contributed += contribution
            strat_wealth += contribution
            for name in bench_units:
                price_today = float(bench_arr[name][day_i])
                bench_units[name] += contribution / price_today

        bench_vals: dict[str, float] = {
            name: bench_units[name] * float(bench_arr[name][day_i])
            for name in bench_units
        }

        if is_month_first:
            entry: dict = {
                "month": month_idx - 1,
                "date": day_date.isoformat(),
                "contributed": round(total_contributed),
                "strategy_value": round(strat_wealth),
            }
            for name, val in bench_vals.items():
                entry[f"{name}_value"] = round(val)
            series.append(entry)

    # Ensure the last calendar day is always represented so the strategy line
    # extends exactly as far as the benchmark lines (fixes missing final point).
    last_day_date = all_dates[-1].date()
    if series and series[-1]["date"] != last_day_date.isoformat():
        bench_vals_last: dict[str, float] = {
            name: bench_units[name] * float(bench_aligned[name].iloc[-1])
            for name in bench_units
        }
        final_entry: dict = {
            "month": month_idx,
            "date": last_day_date.isoformat(),
            "contributed": round(total_contributed),
            "strategy_value": round(strat_wealth),
        }
        for name, val in bench_vals_last.items():
            final_entry[f"{name}_value"] = round(val)
        series.append(final_entry)

    final_strat = series[-1]["strategy_value"] if series else round(strat_wealth)
    final_contrib = series[-1]["contributed"] if series else round(total_contributed)

    def gain_pct(final: float) -> float | None:
        return round((final - final_contrib) / final_contrib * 100, 1) if final_contrib else None

    wealth_vals = pd.Series([s["strategy_value"] for s in series])
    sim_mdd = round(float((wealth_vals / wealth_vals.cummax() - 1).min()) * 100, 2) if len(wealth_vals) > 1 else 0.0

    bench_finals = {name: series[-1].get(f"{name}_value", 0) for name in benchmarks}

    return {
        "fx_assumption": (
            "v19 FX 레이어 적용: 미국 자산(S&P500, NASDAQ, GLD, US 개별주) 포지션 가치·손익을 "
            "일별 USDKRW 환율(yfinance KRW=X)로 원화 환산. "
            "원화 강세 구간에서 달러 자산 수익률이 낮아지고, 약세 구간에서 추가 수익이 발생하는 원화 투자자 관점의 실제 경험을 반영합니다. "
            "KR 자산은 이미 원화 기준이므로 변경 없음."
        ),
        "schedule_desc": (
            "초기 자본 1,000만원 + 월 적립 (0~23개월: 100만원, 24~47개월: 200만원, "
            "48~71개월: 300만원, …). 적립금은 즉시 전략 NAV에 편입. "
            "전략 내부 유휴 현금에는 연 3% 일복리 이자 반영 (v18, MMF 프록시 가정)."
        ),
        "final_contributed": final_contrib,
        "final_strategy_value": final_strat,
        "final_benchmark_values": bench_finals,
        "strategy_gain_on_contributed_pct": gain_pct(final_strat),
        "benchmark_gain_on_contributed_pct": {name: gain_pct(v) for name, v in bench_finals.items()},
        "strategy_mdd_pct": sim_mdd,
        "series": series,
    }




def next_open(market: str, as_of: dt.date, prices: dict[str, pd.DataFrame], markets: dict[str, str]) -> dt.date:
    """The market's first session without a bar yet. On a Korean evening that is tonight in New York and tomorrow in Seoul."""
    seen = [frame.index[frame.index <= pd.Timestamp(as_of)] for ticker, frame in prices.items() if markets.get(ticker) == market]
    last = max((days[-1].date() for days in seen if len(days)), default=as_of)
    return next_trading_day(last, market)


# ──────────────────────────────────────────────────────────────────────────────
# Today's signals — keyed off the headline strategy (single source of truth)
# For chandelier: open positions include stop level & distance-to-stop %
# ──────────────────────────────────────────────────────────────────────────────

def compute_today_signals(
    perf: pd.DataFrame,
    prices: dict[str, pd.DataFrame],
    ticker_reports: dict[str, list[dict]],
    calendar: list[dt.date],
    headline_open_positions: dict,   # raw open_positions dict from the headline run
    headline_label: str,
    reports: list[tuple[dt.date, str, str, int]],
    kospi: pd.Series | None = None,
    regime_aware: bool = False,
    max_positions: int = MAX_POSITIONS,
) -> dict:
    """
    오늘의 신호 — "SOTA 전략이 지금 규칙대로 굴러간다면 일어날 매매" (v15 재정의).

      - 매수 임박(imminent_buys): 최근 5거래일 내 발간된 buy 리포트 중
        아직 미보유인 종목 — 익일 시가 진입이 지금 대기 중인 신호.
        슬롯 여유(slots.available)와 함께 보고.
      - 매도 임박(approaching_stop): 트레일링 스탑 3% 이내 포지션
        + 현재가가 이미 스탑 아래인 포지션(stop_hit=True → 다음 시가 청산).
      - 보유 중(open_positions): 현 포지션 + 스탑 레벨 + 과열계수.
      - 레짐(regime): T- 헤드라인일 때 KOSPI vs 200MA 상태.
        OFF = 유휴 현금 파킹 수익 0% (현금 보유). 진입 자체는 차단하지 않음 — 정직하게 명시.
      - watching(대기)은 카운트만 — 리포트 흐름이지 전략의 임박 신호가 아님.
    """
    as_of = calendar[-1] if calendar else dt.date.today()
    as_of_ts = pd.Timestamp(as_of)
    IMMINENT_BUY_TRADING_DAYS = 5    # 매수 임박: 최근 5거래일 내 리포트
    APPROACHING_STOP_PCT = 0.03      # 3% distance-to-stop threshold

    is_chandelier_family = "chandelier" in headline_label.lower() or "regime" in headline_label.lower()

    open_positions: list[dict] = []
    approaching_stop: list[dict] = []   # 매도 임박 (within 3% of stop, incl. stop hit)
    imminent_buys: list[dict] = []

    # ── 레짐 상태 (T- 계열: KOSPI < 200MA → 파킹 수익 0%) ───────────────────
    regime: dict | None = None
    if kospi is not None:
        kospi_close = asof_value(kospi, as_of)
        kospi_ma200 = asof_value(kospi.rolling(200, min_periods=100).mean(), as_of)
        if kospi_close > 0 and kospi_ma200 > 0:
            state = "ON" if kospi_close >= kospi_ma200 else "OFF"
            if regime_aware:
                note = (
                    "레짐 ON — 유휴 현금이 KOSPI 익스포저로 작동 중."
                    if state == "ON" else
                    "레짐 OFF — KOSPI < 200MA. 유휴 현금은 파킹 대신 현금 이자 연 3% 일복리 (v18). "
                    "신규 진입 규칙 자체는 유지됩니다."
                )
            else:
                note = "레짐 필터 없는 전략 — 참고용 KOSPI 200MA 상태."
            regime = {
                "applies": regime_aware,
                "state": state,
                "kospi_close": round(kospi_close, 2),
                "kospi_ma200": round(kospi_ma200, 2),
                "note": note,
            }

    # ── 보유 중: from headline open_positions dict ──────────────────────────
    already_in: set[str] = set()
    for ticker, pos in (headline_open_positions or {}).items():
        already_in.add(ticker)
        current_price = None
        df = prices.get(ticker)
        if df is not None:
            cv = df["close"].asof(as_of_ts)
            if pd.notna(cv):
                current_price = float(cv)

        entry_price = float(pos.get("entry_price", 0))
        unrealized_pct = round((current_price / entry_price - 1) * 100, 2) if current_price and entry_price else None
        stop_level = pos.get("stop")
        highest = pos.get("highest", entry_price)
        days_elapsed = (as_of - pos["entry_date"]).days if hasattr(pos.get("entry_date"), "date") else (as_of - dt.date.fromisoformat(str(pos.get("entry_date", as_of)))).days

        dist_to_stop_pct = None
        if stop_level and current_price and current_price > 0:
            dist_to_stop_pct = round((current_price - stop_level) / current_price * 100, 2)

        tr_list = ticker_reports.get(ticker, [])
        past_tr = [r for r in tr_list if r["report_date"] <= as_of]
        trigger_schools = sorted({r["school"] for r in past_tr})
        trigger_reports = [
            {
                "school": r["school"],
                "report_date": r["report_date"].isoformat(),
                "target_price": r["target_price"],
                "stated_upside_pct": r["stated_upside_pct"],
            }
            for r in sorted(past_tr, key=lambda x: x["report_date"], reverse=True)[:5]
        ]

        # Extension gauge (visible regardless of strategy family)
        ext_val = compute_extension(df, as_of) if df is not None else None

        pos_info: dict = {
            "ticker": ticker,
            "market": pos.get("market", "KR"),
            "display_name": pos.get("display_name", ticker),
            "entry_date": pos["entry_date"].isoformat() if hasattr(pos.get("entry_date"), "isoformat") else str(pos.get("entry_date", "")),
            "entry_price": round(entry_price, 4),
            "current_price": round(current_price, 4) if current_price else None,
            "unrealized_pct": unrealized_pct,
            "days_elapsed": days_elapsed,
            "highest_since_entry": round(float(highest), 4) if highest else None,
            "extension": ext_val,   # ATR% multiple from 50-MA (과열 게이지)
            "trigger_schools": trigger_schools,
            "trigger_reports": trigger_reports,
            "entry_reason": pos.get("entry_reason", ""),   # v18: 왜 진입했는가
        }
        if is_chandelier_family:
            # Round stop to exchange tick size (display boundary — conservative floor).
            # dist_to_stop_pct is recomputed from the rounded stop so UI percentages are consistent.
            market_code = pos.get("market", "KR")
            rounded_stop = round_to_tick(float(stop_level), market_code) if stop_level else None
            pos_info["stop_level"] = rounded_stop
            if rounded_stop and current_price and current_price > 0:
                dist_to_stop_pct = round((current_price - rounded_stop) / current_price * 100, 2)
            pos_info["dist_to_stop_pct"] = dist_to_stop_pct
            pos_info["stop_hit"] = bool(dist_to_stop_pct is not None and dist_to_stop_pct <= 0)

        open_positions.append(pos_info)

        # 매도 임박: within 3% of stop (스탑 터치 포함 — dist ≤ 0)
        if is_chandelier_family and dist_to_stop_pct is not None and dist_to_stop_pct <= APPROACHING_STOP_PCT * 100:
            approaching_stop.append(pos_info)

    open_positions.sort(key=lambda x: (x.get("dist_to_stop_pct") or 999))
    slots_available = max(0, max_positions - len(open_positions))

    # ── 매수 임박: 최근 5거래일 내 발간 buy 리포트, 미보유 ───────────────────
    recent_days = calendar[-IMMINENT_BUY_TRADING_DAYS:] if len(calendar) >= IMMINENT_BUY_TRADING_DAYS else calendar
    imminent_cutoff = recent_days[0] if recent_days else as_of
    recent_by_ticker: dict[str, list[dict]] = {}
    for rdate, ticker, source, n_clubs in reports:
        if imminent_cutoff <= rdate <= as_of and ticker not in already_in:
            tr_list = ticker_reports.get(ticker, [])
            match = next((r for r in tr_list if r["report_date"] == rdate), None)
            if match is not None:
                bucket = recent_by_ticker.setdefault(ticker, [])
                if not any(r["report_date"] == rdate for r in bucket):
                    bucket.append(match)

    markets = {ticker: rows[0].get("market", "KR") for ticker, rows in ticker_reports.items() if rows}
    opens = {market: next_open(market, as_of, prices, markets) for market in ("KR", "US")}
    for ticker, recent_reports in recent_by_ticker.items():
        # The share's own market decides, as in build_pending_entries: a US report of Monday is bought on Tuesday night,
        # so it is no order yet on Monday evening and still one on Tuesday evening.
        market = markets[ticker]
        recent_reports = [r for r in recent_reports if next_trading_day(r["report_date"], market) <= opens[market]]
        if not recent_reports:
            continue
        latest = max(recent_reports, key=lambda x: x["report_date"])
        latest_rdate = latest["report_date"]
        entry_day = next_trading_day(latest_rdate, market)
        entry_pending = entry_day == opens[market]
        entry_basis_date = None if entry_pending else entry_day
        entry_basis_price = None
        if entry_basis_date and ticker in prices:
            df = prices[ticker]
            ts = pd.Timestamp(entry_basis_date)
            if ts in df.index:
                entry_basis_price = float(df.loc[ts]["open"])

        # v18: 매수 사유 텍스트 — 헤드라인(샹들리에 패밀리) 진입 규칙 그대로
        _trigger_txt = ", ".join(
            f"{r['school']} {r['report_date'].isoformat()}"
            for r in sorted(recent_reports, key=lambda x: x["report_date"], reverse=True)
        )
        imminent_buys.append({
            "ticker": ticker,
            "market": market,
            "display_name": latest["display_name"],
            "n_schools": len({r["school"] for r in recent_reports}),
            "entry_basis_date": entry_basis_date.isoformat() if entry_basis_date else None,
            "entry_basis_price": round(entry_basis_price, 4) if entry_basis_price else None,
            "entry_pending": entry_pending,   # True = 익일 시가 진입이 아직 미래
            "entry_reason": f"학회 매수리포트 발간 → 익일 시가 진입 (트리거: {_trigger_txt})",
            "trigger_schools": sorted({r["school"] for r in recent_reports}),
            "trigger_reports": [
                {
                    "school": r["school"],
                    "report_date": r["report_date"].isoformat(),
                    "target_price": r["target_price"],
                    "stated_upside_pct": r["stated_upside_pct"],
                }
                for r in sorted(recent_reports, key=lambda x: x["report_date"], reverse=True)
            ],
        })

    imminent_buys.sort(key=lambda x: x["entry_basis_date"] or "9999", reverse=True)

    # ── 대기(watching) 카운트만: 유효 리포트 보유 종목 중 미보유 ─────────────
    # 목록은 전략의 "임박 신호"가 아니라 리포트 흐름 — 아카이브로 안내.
    watching_count = 0
    for ticker in set(ticker_reports.keys()) & set(prices.keys()):
        if ticker in already_in:
            continue
        if any(r["report_date"] <= as_of for r in ticker_reports.get(ticker, [])):
            watching_count += 1

    return {
        "as_of": as_of.isoformat(),
        "headline_strategy": headline_label,
        "disclaimer": "백테스트 규칙의 기계적 적용이며 투자 권유가 아닙니다. 과거 데이터 기반 시뮬레이션으로 미래 수익을 보장하지 않습니다.",
        "regime": regime,
        "slots": {
            "max_positions": max_positions,
            "open": len(open_positions),
            "available": slots_available,
        },
        "open_positions": open_positions,
        "approaching_stop": approaching_stop,
        "imminent_buys": imminent_buys,
        "watching_count": watching_count,
        "counts": {
            "open": len(open_positions),
            "approaching_stop": len(approaching_stop),
            "imminent_buys": len(imminent_buys),
            "watching": watching_count,
        },
    }




# ──────────────────────────────────────────────────────────────────────────────
# main
# ──────────────────────────────────────────────────────────────────────────────

def load_benchmarks() -> tuple[pd.Series, pd.Series, pd.Series, pd.Series, pd.Series]:
    """Load every required observed series before computing publishable results.

    A feed failure must stop publication; synthetic constant/proxy prices change
    the AllWeather strategy and its benchmark instead of repairing missing data.
    """
    series = []
    for name, loader in (("KOSPI", load_kospi), ("S&P500", load_sp500),
                         ("NASDAQ", load_nasdaq), ("GLD", load_gld), ("USDKRW", load_usdkrw)):
        observed = loader()
        if observed.empty or not np.isfinite(observed.to_numpy()).all() or (observed <= 0).any():
            raise ValueError(f"{name} requires finite, positive observed benchmark prices")
        print(f"  {name}: {observed.index[0].date()} to {observed.index[-1].date()}", flush=True)
        series.append(observed)
    set_usdkrw(series[4])
    return tuple(series)


def load_dca_benchmarks(index: pd.DatetimeIndex) -> dict[str, pd.Series]:
    """Monthly-contribution comparisons from build_benchmarks.py, in KRW on the strategy calendar."""
    frame = pd.read_csv(lake.GOLD_BENCHMARKS, index_col=0, parse_dates=True)
    if fx._USDKRW is None:
        raise ValueError("USDKRW: no quotes to value the US benchmarks in KRW")
    usdkrw = align_causal_quotes(fx._USDKRW, index, "USDKRW")
    out = {}
    for name in frame.columns:
        series = align_causal_quotes(frame[name].dropna(), index, name)
        out[name] = series * usdkrw if name in ("NASDAQ100", "SP500", "US_TOP10") else series
    return out


def load_total_return_benchmarks() -> tuple[pd.Series, pd.Series, pd.Series]:
    """Dividend-reinvested KOSPI, S&P500 and NASDAQ for the buy-and-hold comparisons."""
    series = []
    for name, loader in (("KOSPI TR", load_kospi_total_return), ("S&P500 TR", load_sp500_total_return),
                         ("NASDAQ TR", load_nasdaq_total_return)):
        observed = loader()
        if observed.empty or not np.isfinite(observed.to_numpy()).all() or (observed <= 0).any():
            raise ValueError(f"{name} requires finite, positive observed benchmark prices")
        print(f"  {name}: {observed.index[0].date()} to {observed.index[-1].date()}", flush=True)
        series.append(observed)
    return tuple(series)


RETIRED_TRIALS_PATH = Path(__file__).parent / "backtest" / "retired_trials.json"


def main() -> int:
    print("Loading report data...", flush=True)
    perf_all = pd.read_csv(REPORT_PERFORMANCE_CSV, encoding="utf-8-sig")

    # ── Load both KR and US buy reports
    perf = perf_all[
        perf_all["ticker"].notna()
        & perf_all["report_date"].notna()
        & (perf_all["rating_class"] == "buy")
        & (perf_all["report_date"] >= UNIVERSE_START.isoformat())
    ].copy()

    # Normalise ticker keys
    def normalise_ticker(row: pd.Series) -> str:
        market = str(row.get("market", "KR"))
        t = str(row["ticker"])
        return t.zfill(6) if market == "KR" else t

    perf["ticker_key"] = perf.apply(normalise_ticker, axis=1)

    kr_count = (perf["market"] == "KR").sum()
    us_count = (perf["market"] == "US").sum()
    print(f"  {len(perf)} buy reports: {kr_count} KR + {us_count} US  "
          f"({perf.report_date.min()} to {perf.report_date.max()})", flush=True)

    # Build per-ticker report metadata
    ticker_reports = build_ticker_reports(perf)

    # Point-in-time school coverage: future reports must not alter earlier consensus counts.
    ticker_club_count = point_in_time_school_counts(perf)


    # Prices come from the price step (build_report_performance.py); a ticker without a file is left out here.
    # ── Load prices (KR + US)
    print("Loading stock prices...", flush=True)
    prices: dict[str, pd.DataFrame] = {}
    for _, row in perf.iterrows():
        tk = row["ticker_key"]
        market = str(row.get("market", "KR"))
        if tk not in prices:
            df = load_prices(str(row["ticker"]), market)
            if df is not None:
                prices[tk] = df

    # ── Build reports list using ticker_key
    reports: list[tuple[dt.date, str, str, int]] = []
    for _, row in perf.iterrows():
        tk = row["ticker_key"]
        if tk not in prices:
            continue
        try:
            rdate = dt.date.fromisoformat(str(row["report_date"]))
        except ValueError:
            continue
        n_clubs = ticker_club_count.get((tk, rdate), 1)
        source = Path(str(row["source_file"])).name
        reports.append((rdate, tk, source, n_clubs))
    reports.sort()

    kr_with_prices = len({r[1] for r in reports if r[1][0].isdigit()})
    us_with_prices = len({r[1] for r in reports if not r[1][0].isdigit()})
    print(f"  {len(reports)} reports with price data, "
          f"{kr_with_prices} KR tickers + {us_with_prices} US tickers", flush=True)

    # Consensus-only reports
    consensus_reports = [(d, t, s, n) for d, t, s, n in reports if n >= 2]
    print(f"  {len(consensus_reports)} consensus (≥2 clubs) reports, "
          f"{len({r[1] for r in consensus_reports})} tickers", flush=True)

    # ── Calendar (merged KR + US trading days)
    raw_calendar = sorted({d for df in prices.values() for d in frame_dates(df)})
    calendar = [d for d in raw_calendar if d >= SIM_START]
    if not calendar:
        print("ERROR: no calendar dates after SIM_START", flush=True)
        return 1
    print(f"  Calendar (clipped): {calendar[0]} to {calendar[-1]}", flush=True)

    # ── v8: all reports (single-club included) used as entry signals
    print(f"  Total signal reports (all clubs): {len(reports)}", flush=True)
    print(f"  Consensus (≥2 clubs) subset: {len([(d,t,s,n) for d,t,s,n in reports if n>=2])} reports", flush=True)

    # ── Load benchmarks
    print("Loading benchmarks...", flush=True)
    kospi, sp500, nasdaq, gld, usdkrw_series = load_benchmarks()
    # Comparisons against buying the index use total-return series; signals and parking use the price indices.
    kospi_tr, sp500_tr, nasdaq_tr = load_total_return_benchmarks()

    strat_start = calendar[0]
    strat_end = calendar[-1]
    all_weather = compute_all_weather(kospi, sp500, nasdaq, gld, strat_start, strat_end)

    # ══════════════════════════════════════════════════════════════════════════
    # The adopted strategies. All use the same reports, costs and position sizing; parameters are
    # literature defaults except W's chandelier values, chosen once in-sample and committed (chandelier_params.json).
    # Every other variant ever tested is in retired_trials.json and still counts in the DSR.
    # ══════════════════════════════════════════════════════════════════════════
    print("\n── Running strategies ──", flush=True)

    def run_strategies() -> tuple[dict[str, dict], dict]:
        def report(r: dict) -> dict:
            print(f"   IS sharpe={r['in_sample'].get('sharpe')}  OOS sharpe={r['out_of_sample'].get('sharpe')}", flush=True)
            return r

        common = dict(ticker_reports=ticker_reports, record_full_trades=True)

        # Monthly optimiser weights are a pure function of that month's return matrix: cached by its hash.
        s_cache_key = strategies._research_code_fingerprint()
        s_memo: dict = {}
        if not strategies.FORCE_RETUNE and strategies.S_WEIGHTS_CACHE_PATH.exists():
            try:
                with open(strategies.S_WEIGHTS_CACHE_PATH, "rb") as fh:
                    stored_key, stored = pickle.load(fh)
                if stored_key == s_cache_key:
                    s_memo = stored.get("msharpe", {})
            except Exception:
                pass
        print("S. max-Sharpe 포트폴리오 최적화...", flush=True)
        result_S = report(run_portfolio_opt(prices, reports, calendar, label="S_msharpe", variant="msharpe",
                                            weights_memo=s_memo, **common))
        try:
            strategies.S_WEIGHTS_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
            with open(strategies.S_WEIGHTS_CACHE_PATH, "wb") as fh:
                pickle.dump((s_cache_key, {"msharpe": s_memo}), fh, protocol=pickle.HIGHEST_PROTOCOL)
        except Exception as e:
            print(f"  WARNING: S-weights cache write failed: {e}", flush=True)

        optuna_meta = chandelier_params(prices, reports, calendar, ticker_reports=ticker_reports)
        best_params = optuna_meta["best_params"]
        t_atr_period = int(best_params["atr_period"])
        t_atr_mult = float(best_params["atr_mult"])
        t_max_pos = int(best_params["max_positions"])

        print("W. 올웨더-샹들리에 (idle cash → 올웨더 파킹)...", flush=True)
        result_W = report(run_parking_core_chandelier(
            prices, reports, calendar, label="W_allweather_chandelier", parking=all_weather,
            atr_period=t_atr_period, atr_mult=t_atr_mult, max_positions=t_max_pos,
            regime_aware=False, parking_name="올웨더", **common))

        return {
            "S_msharpe": result_S,
            "W_allweather_chandelier": result_W,
        }, optuna_meta

    all_strategies, optuna_meta = run_strategies()
    best_params = optuna_meta["best_params"]
    t_atr_period, t_atr_mult = int(best_params["atr_period"]), float(best_params["atr_mult"])
    t_max_pos = int(best_params["max_positions"])

    # The same strategies at every slippage assumption. Selection, trades and signals use the base case only.
    cost_cases = []
    for friction in costs.FRICTIONS:
        case = costs.case(friction)
        if case == costs.BASE:
            runs = all_strategies
        else:
            print(f"\n── Again with slippage and commission of {friction:.2%} each way ──", flush=True)
            with costs.using(case):
                runs, _ = run_strategies()
        cost_cases.append({"friction": friction, "buy": case.buy, "sell": case.sell, "base": case == costs.BASE,
                           "strategies": {k: {"cagr_pct": r["metrics"]["cagr_pct"], "mdd_pct": r["metrics"]["mdd_pct"],
                                              "is_sharpe": r["in_sample"].get("sharpe"),
                                              "oos_sharpe": r["out_of_sample"].get("sharpe")} for k, r in runs.items()}})

    # ── Per-strategy KOSPI/올웨더 DCA ratio (final strategy wealth / benchmark DCA wealth)
    kospi_dca_ratios: dict[str, dict[str, float | None]] = {}
    for key, r in all_strategies.items():
        ws_tmp = compute_wealth_simulation_multi(
            r["nav_df"], {"KOSPI": kospi_tr, "AllWeather": all_weather}, strat_start, strat_end)
        strat_final = ws_tmp["final_strategy_value"]
        kospi_final = ws_tmp["final_benchmark_values"].get("KOSPI", 1)
        aw_final = ws_tmp["final_benchmark_values"].get("AllWeather", 1)
        is_ratios = _is_dca_ratios(r["nav_df"], kospi_tr, all_weather)
        kospi_dca_ratios[key] = {
            "full_ratio": round(strat_final / kospi_final, 3) if kospi_final and kospi_final > 0 else None,
            "aw_ratio": round(strat_final / aw_final, 3) if aw_final and aw_final > 0 else None,
            "is_ratio": is_ratios["kospi"],
            "aw_is_ratio": is_ratios["allweather"],
        }

    # ── Headline: the one in place unless another leads clearly in sample (choose_headline). OOS and full-period values are
    # descriptive: they were seen during earlier research, so they are not an untouched holdout.
    headline_key = choose_headline(all_strategies)
    headline = all_strategies[headline_key]
    headline_label = headline_key
    print(f"\nHeadline: {headline_key}  IS sharpe={headline['in_sample'].get('sharpe')}  "
          f"OOS sharpe={headline['out_of_sample'].get('sharpe')}", flush=True)

    def _vf(v) -> str:
        return "—" if v is None else f"{v}"

    strategy_verdicts: dict[str, dict[str, str]] = {}
    for key, r in all_strategies.items():
        is_s, oos_s = r["in_sample"].get("sharpe"), r["out_of_sample"].get("sharpe")
        ratio = kospi_dca_ratios[key]["full_ratio"]
        if key == headline_key:
            chip, reason = "SOTA", (f"대표 전략 (다른 전략의 IS 샤프가 {LEAD} 이상 높아지면 교체) — "
                                    f"IS {_vf(is_s)} · OOS {_vf(oos_s)} · vs KOSPI DCA {_vf(ratio)}x")
        else:
            chip, reason = "채택", f"비교 세트 — IS {_vf(is_s)} · OOS {_vf(oos_s)} · vs KOSPI DCA {_vf(ratio)}x"
        strategy_verdicts[key] = {"verdict": chip, "verdict_reason": reason}

    # ── Wealth simulation on headline
    print("\nComputing wealth simulations...", flush=True)
    headline_nav: pd.Series = headline["nav_df"]
    assert headline_nav.index[0].date() >= SIM_START
    benchmarks_for_sim = load_dca_benchmarks(headline_nav.index)
    wealth_sim = compute_wealth_simulation_multi(headline_nav, benchmarks_for_sim, strat_start, strat_end)
    print(f"  Strategy final: {wealth_sim['final_strategy_value']:,}원", flush=True)
    strat_wealth_sims: dict[str, dict] = {}
    for key, r in all_strategies.items():
        ws = wealth_sim if key == headline_key else compute_wealth_simulation_multi(
            r["nav_df"], benchmarks_for_sim, strat_start, strat_end)
        strat_wealth_sims[key] = {"series": ws["series"]}

    lake.GOLD_NAV.write_text(json.dumps(daily_values({k: r["nav_df"] for k, r in all_strategies.items()}, benchmarks_for_sim)), encoding="utf-8")

    # ── Today's signals — keyed off the headline strategy (single source of truth)
    print(f"\nComputing today's signals (headline: {headline_key})...", flush=True)
    headline_open_pos_raw = headline.get("open_positions", {})
    if not isinstance(headline_open_pos_raw, dict):
        headline_open_pos_raw = {}
    today_signals = compute_today_signals(
        perf, prices, ticker_reports, calendar,
        headline_open_positions=headline_open_pos_raw,
        headline_label=headline_label,
        reports=reports,
        kospi=kospi,
        regime_aware=False,
        max_positions=(t_max_pos if headline_key == "W_allweather_chandelier" else MAX_POSITIONS),
    )
    print(f"  Open: {today_signals['counts']['open']}, "
          f"Approaching stop: {today_signals['counts']['approaching_stop']}, "
          f"Imminent buys (5td): {today_signals['counts']['imminent_buys']}, "
          f"Watching: {today_signals['counts']['watching']}", flush=True)

    print("\nExporting trade CSVs...", flush=True)
    for key, r in all_strategies.items():
        export_trades_csv(r.get("trades", []), TRADES_DIR / f"{key}.csv")

    # ── Multiple-testing deflation over every variant ever tried, plus walk-forward windows
    print("\nComputing DSR (multiple-testing deflation) + walk-forward windows...", flush=True)
    retired = json.loads(RETIRED_TRIALS_PATH.read_text(encoding="utf-8"))
    dsr_stats = compute_dsr_stats(all_strategies, retired=retired["daily_sharpe"])
    walkforward = compute_walkforward(all_strategies, kospi_tr)
    _h_dsr = dsr_stats.get(headline_key, {})
    print(f"  trials N={_h_dsr.get('n_trials')}  SR0(ann)={_h_dsr.get('sr0_annualized')}  "
          f"headline DSR={_h_dsr.get('dsr')}", flush=True)

    multi_strategy_summary = build_multi_strategy_summary(
        all_strategies, kospi_dca_ratios=kospi_dca_ratios, verdicts=strategy_verdicts,
        dsr_stats=dsr_stats, walkforward=walkforward)

    def _serialize_open_positions(raw: dict) -> list[dict]:
        result_list = []
        for t, p in raw.items():
            entry_date_val = p.get("entry_date", "")
            entry_date_str = entry_date_val.isoformat() if hasattr(entry_date_val, "isoformat") else str(entry_date_val)
            stop_val = p.get("stop", 0) or 0
            last_close_val = p.get("last_close", p.get("entry_price", 0))
            market_code = p.get("market", "KR")
            df_pos = prices.get(t)
            result_list.append({
                "ticker": t,
                "market": market_code,
                "display_name": p.get("display_name", t),
                "entry_date": entry_date_str,
                "entry": round(float(p.get("entry_price", 0)), 4),
                "last_close": round(float(last_close_val), 4),
                "stop": round_to_tick(float(stop_val), market_code) if stop_val else 0,
                "return_pct": round((p["shares"] * float(last_close_val) / float(p.get("cost", 1)) - 1) * 100, 2),
                "source": p.get("source", ""),
                "n_clubs": p.get("n_clubs", 1),
                "extension": compute_extension(df_pos, calendar[-1]) if df_pos is not None else None,
                "entry_reason": p.get("entry_reason", ""),
            })
        return result_list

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
            "headline_strategy": headline_label,
            "headline_key": headline_key,
            "anti_overfit_note": "S는 문헌 표준값 고정. W의 샹들리에 값은 인샘플 2-폴드로 한 번 고른 값(optuna_chandelier). 주변 값 시험은 parameters.json.",
        },
        "metrics": headline["metrics"],
        "in_sample": headline.get("in_sample", {}),
        "out_of_sample": headline.get("out_of_sample", {}),
        "yearly": headline["yearly"],
        "multi_strategy": {
            "strategies": multi_strategy_summary,
            "headline_key": headline_key,
            "verdict_rules": (
                "SOTA = 타이브레이크(IS 샤프 → OOS 샤프 → 전체 기간 부의 비율 vs KOSPI DCA) 1위. "
                f"채택 = 나머지 비교 세트. 미작동·낙폭 과대·비용 사망·벤치마크 하회로 기각된 {len(retired['daily_sharpe'])}개 변형은 "
                "더 계산하지 않지만 다중검정 보정의 시도 수에는 남는다. "
                "판정과 사유는 매 백테스트 실행 시 실제 수치에서 생성 — 프런트엔드 하드코딩 없음."
            ),
            "strategy_wealth_sims": strat_wealth_sims,
            "dsr_note": (
                f"Deflated Sharpe Ratio (Bailey & López de Prado 2014). N={_h_dsr.get('n_trials')}개 변형을 "
                "같은 데이터에서 시도해 최고를 골랐으므로, 무정보 시도에서 기대되는 최대 샤프 "
                f"SR0(연환산 {_h_dsr.get('sr0_annualized')})를 차감해 평가. 은퇴한 변형은 "
                "은퇴 시점 샤프로 계산에 남는다. DSR = P(진짜 샤프 > SR0), "
                "왜도·첨도 보정 포함. DSR ≥ 0.95면 선택 편향을 감안해도 유의. "
                "PSR = P(진짜 샤프 > 0), 단일 전략 기준."
            ),
            "walkforward_by_strategy": {key: v["windows"] for key, v in walkforward.items()},
            "yearly_by_strategy": {key: r["yearly"] for key, r in all_strategies.items()},
        },
        "optuna_chandelier": {
            "adopted": True,
            "best_params": best_params,
            "fold1_sharpe": optuna_meta.get("fold1_sharpe"),
            "fold2_sharpe": optuna_meta.get("fold2_sharpe"),
            "tuned_on": optuna_meta.get("tuned_on"),
            "n_trials": optuna_meta.get("n_trials"),
            "search_space": optuna_meta.get("search_space", {}),
            "methodology": optuna_meta.get("methodology", ""),
        },
        "wealth_sim": wealth_sim,
        "open_positions": _serialize_open_positions(headline_open_pos_raw),
        "signals": today_signals,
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

    OUT_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\nWrote {OUT_PATH.relative_to(ROOT).as_posix()}", flush=True)

    # The model book follows the headline, the funded account its own mandate. If one fails, yesterday's file stays,
    # export_web marks the book stale and pipeline_health warns; the research result above still publishes.
    from sota_portfolio import write as write_sota_portfolio
    from funded_account import capture as capture_funded_account
    try:
        write_sota_portfolio(payload, headline, prices=prices, calendar=calendar)
    except Exception as exc:
        print(f"::error::model book not updated: {type(exc).__name__}: {exc}", flush=True)
    try:
        account_prices = dict(prices)
        for market, ticker in sorted(recorded_shares()):
            if ticker not in prices and (df := load_prices(ticker, market)) is not None:
                account_prices[ticker] = df
        capture_funded_account(as_of=calendar[-1].isoformat(), positions=headline.get("open_positions", {}), prices=account_prices,
                               core={"INDEX:KOSPI": kospi, "INDEX:SP500": sp500}, reports=reports, ticker_reports=ticker_reports,
                               policy={"atr_period": t_atr_period, "atr_mult": t_atr_mult, "max_positions": t_max_pos})
    except Exception as exc:
        print(f"::error::funded account not updated: {type(exc).__name__}: {exc}", flush=True)
    return 0


if __name__ == "__main__":
    # --retune: search W's chandelier parameters again (rewrites backtest/chandelier_params.json) and recompute
    # every monthly optimiser weight.
    # (Price-frame caches in data/gold/_cache/price_frames/ auto-invalidate on CSV change.)
    if "--retune" in sys.argv[1:]:
        strategies.FORCE_RETUNE = True
        print("[--retune] chandelier search and optimiser weights recomputed", flush=True)
    status = main()
    from lake_prices import flush_bronze
    flush_bronze()  # a failed bronze write must fail the run; atexit cannot change the exit code
    sys.exit(status)
