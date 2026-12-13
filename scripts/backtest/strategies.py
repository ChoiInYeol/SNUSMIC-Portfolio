# -*- coding: utf-8 -*-
from __future__ import annotations

import datetime as dt
import hashlib
import json
import heapq
import math
from importlib.metadata import version
from pathlib import Path

import numpy as np
import pandas as pd

from . import fx
from .config import *  # noqa: F401,F403
from .config import (ROOT, ATR_PERIOD, MAX_POSITIONS, POSITION_WEIGHT,
    COST_PER_SIDE, REGIME_MA, CHANDELIER_ATR_MULT, MA200_MONTHLY_CHECK,
    CASH_YIELD_DAILY, IS_END, OOS_START, PRICE_DIR, GOLD_CACHE)
from .fx import _fx, set_usdkrw
from .warehouse import (load_prices, load_kospi, _fast_asof_raw, asof_value, asof_col,
    _px, _has_day, _fast_frame, frame_dates)


def _atr_name(df: pd.DataFrame, period: int) -> str:
    """The precomputed ATR column for this period; missing periods are invalid."""
    column = {20: "atr20", 42: "atr", 63: "atr63"}.get(period)
    if column is None or column not in df.columns:
        raise ValueError(f"ATR({period}) is unavailable; refusing period fallback")
    return column


def _regime_risk_on(index: pd.Series, ma200: pd.Series, day: dt.date) -> bool:
    """Regime gate for day's parking return, decided with the prior close only.

    The return for ``day`` runs from the previous close to ``day``'s close, so the
    decision may not read ``day``'s close or its 200MA (same-day look-ahead).
    """
    prior = day - dt.timedelta(days=1)
    ma200_val = asof_value(ma200, prior)
    return ma200_val <= 0 or asof_value(index, prior) >= ma200_val
from .accounting import (build_ticker_reports, find_trigger_reports,
    _report_trigger_reason, round_to_tick, first_trading_day_after,
    first_trading_day_on_or_after, months_later, _get_quote, _last_month_open,
    build_pending_entries, _try_enter, _close_trade, liquidate_unquoted)
from .metrics import _compute_result, compute_extension, excess_sharpe


# ──────────────────────────────────────────────────────────────────────────────
# Strategy A/B: Immediate entry, fixed hold period
# ──────────────────────────────────────────────────────────────────────────────

def run_fixed_hold(
    prices: dict[str, pd.DataFrame],
    reports: list[tuple[dt.date, str, str, int]],
    calendar: list[dt.date],
    hold_months: int,
    label: str,
    ticker_reports: dict[str, list[dict]] | None = None,
    record_full_trades: bool = False,
) -> dict:
    """Immediate entry, sell after hold_months. All single reports OK (v8: no consensus gate)."""
    START_CAPITAL = 100_000_000
    cash = float(START_CAPITAL)
    positions: dict[str, dict] = {}
    nav_series: list[tuple[str, float]] = []
    trades: list[dict] = []
    scheduled_exits: dict[str, dt.date] = {}

    pending_entries = build_pending_entries(reports, calendar, consensus_only=False, prices=prices)

    for day in calendar:
        day_ts = pd.Timestamp(day)
        cash *= (1 + CASH_YIELD_DAILY)  # v18: 유휴 현금 일복리 이자 (연 3% MMF 프록시)
        cash += liquidate_unquoted(positions, prices, day, trades, ticker_reports, record_full_trades)

        # Execute scheduled exits
        to_exit = [t for t, d in list(scheduled_exits.items()) if d <= day and t in positions]
        for ticker in to_exit:
            pos = positions[ticker]
            q = _get_quote(prices, ticker, day)
            if q is None or float(q["open"]) <= 0:
                continue
            exit_price = float(q["open"])
            cash += pos["shares"] * exit_price * _fx(pos.get("market", "KR"), day) * (1 - COST_PER_SIDE)
            trades.append(_close_trade(ticker, pos, day, exit_price, f"{hold_months}개월_만기",
                                       ticker_reports, record_full_trades, None))
            del positions[ticker]
            del scheduled_exits[ticker]

        # Execute pending entries
        if day in pending_entries:
            nav_now = cash + sum(p["shares"] * p["last_close"] * p.get("fx", 1.0) for p in positions.values())
            slots = MAX_POSITIONS - len(positions)
            candidates = list({t: (t, s, nc) for t, s, nc in pending_entries[day] if t not in positions}.values())
            for ticker, source, n_clubs in candidates[:slots]:
                pos, cash = _try_enter(ticker, source, n_clubs, day, prices, positions, cash, nav_now, ticker_reports)
                if pos is not None:
                    pos["entry_reason"] += f" · {hold_months}개월 고정 보유"
                    positions[ticker] = pos
                    exit_target = months_later(day, hold_months)
                    exit_day = first_trading_day_on_or_after(exit_target, calendar)
                    if exit_day:
                        scheduled_exits[ticker] = exit_day

        # Update last_close
        for ticker, pos in positions.items():
            df = prices.get(ticker)
            if df is not None and _has_day(df, day_ts):
                pos["last_close"] = _px(df, day_ts, "close")
                pos["fx"] = _fx(pos.get("market", "KR"), day)

        nav = cash + sum(p["shares"] * p["last_close"] * p.get("fx", 1.0) for p in positions.values())
        nav_series.append((day.isoformat(), nav))

    # Force-close remaining
    last_day = calendar[-1]
    for ticker, pos in list(positions.items()):
        trades.append(_close_trade(ticker, pos, last_day, pos["last_close"], "데이터_종료_미청산",
                                   ticker_reports, record_full_trades, None))

    return _compute_result(nav_series, trades, START_CAPITAL, label, open_positions=positions)


# ──────────────────────────────────────────────────────────────────────────────
# Strategy C: Narrative Hold — exit on 200MA + below entry (Faber 2007)
# Checked monthly. Hold indefinitely if thesis intact.
# ──────────────────────────────────────────────────────────────────────────────

def run_narrative_hold(
    prices: dict[str, pd.DataFrame],
    reports: list[tuple[dt.date, str, str, int]],
    calendar: list[dt.date],
    label: str,
    ticker_reports: dict[str, list[dict]] | None = None,
    record_full_trades: bool = False,
    momentum_filter_entry: bool = False,
) -> dict:
    """
    진입: 단독 커버 포함 즉시 진입 (v8: 컨센서스 게이트 제거)
    청산: 월말 체크 — close < 200MA AND close < entry_price → 다음 거래일 시가 청산
    (Faber 2007 10-month SMA rule 정신: 추세 아래로 돌아오면 EXIT)
    momentum_filter_entry=True: 진입 시 close > 200MA 조건 추가 (Strategy F)
    """
    START_CAPITAL = 100_000_000
    cash = float(START_CAPITAL)
    positions: dict[str, dict] = {}
    nav_series: list[tuple[str, float]] = []
    trades: list[dict] = []
    pending_exits: set[str] = set()  # flagged at month-end, executed next open

    pending_entries = build_pending_entries(reports, calendar, consensus_only=False, prices=prices)

    # Build set of month-end dates
    cal_s = pd.Series(calendar)
    month_ends: set[dt.date] = set(
        cal_s.groupby(cal_s.apply(lambda d: (d.year, d.month))).last().values
    )

    for day in calendar:
        day_ts = pd.Timestamp(day)
        cash *= (1 + CASH_YIELD_DAILY)  # v18: 유휴 현금 일복리 이자 (연 3% MMF 프록시)
        cash += liquidate_unquoted(positions, prices, day, trades, ticker_reports, record_full_trades,
                                   pending_exits)

        # Execute pending exits (flagged previous month-end)
        to_exit = [t for t in sorted(pending_exits) if t in positions]
        for ticker in to_exit:
            pos = positions[ticker]
            q = _get_quote(prices, ticker, day)
            if q is None or float(q["open"]) <= 0:
                continue
            exit_price = float(q["open"])
            cash += pos["shares"] * exit_price * _fx(pos.get("market", "KR"), day) * (1 - COST_PER_SIDE)
            trades.append(_close_trade(ticker, pos, day, exit_price, "thesis_break_200MA",
                                       ticker_reports, record_full_trades, None))
            del positions[ticker]
            pending_exits.discard(ticker)

        # Execute pending entries
        if day in pending_entries:
            nav_now = cash + sum(p["shares"] * p["last_close"] * p.get("fx", 1.0) for p in positions.values())
            slots = MAX_POSITIONS - len(positions)
            candidates = list({t: (t, s, nc) for t, s, nc in pending_entries[day] if t not in positions}.values())
            for ticker, source, n_clubs in candidates[:slots]:
                pos, cash = _try_enter(ticker, source, n_clubs, day, prices, positions, cash, nav_now,
                                       ticker_reports, momentum_filter=momentum_filter_entry)
                if pos is not None:
                    if momentum_filter_entry:
                        pos["entry_reason"] += " · 진입 조건: 시가 > 200MA (모멘텀 필터 통과)"
                    positions[ticker] = pos

        # Update last_close and MA
        for ticker, pos in positions.items():
            df = prices.get(ticker)
            if df is not None and _has_day(df, day_ts):
                pos["last_close"] = _px(df, day_ts, "close")
                pos["fx"] = _fx(pos.get("market", "KR"), day)

        # Month-end thesis-break check (Faber rule: monthly check)
        if day in month_ends:
            for ticker, pos in list(positions.items()):
                df = prices.get(ticker)
                if df is None:
                    continue
                close = pos["last_close"]
                entry_p = pos["entry_price"]
                ma200_val = asof_col(df, "ma200", day)
                # Thesis break: close below 200MA AND below entry price
                if ma200_val > 0 and close < ma200_val and close < entry_p:
                    pending_exits.add(ticker)

        nav = cash + sum(p["shares"] * p["last_close"] * p.get("fx", 1.0) for p in positions.values())
        nav_series.append((day.isoformat(), nav))

    # Force-close remaining
    last_day = calendar[-1]
    for ticker, pos in list(positions.items()):
        trades.append(_close_trade(ticker, pos, last_day, pos["last_close"], "데이터_종료_미청산",
                                   ticker_reports, record_full_trades, None))

    return _compute_result(nav_series, trades, START_CAPITAL, label, open_positions=positions)


# ──────────────────────────────────────────────────────────────────────────────
# Strategy D: Chandelier Ratchet — ATR(42)×5 trailing from highest-high
# Wide enough to let multibaggers breathe.
# ──────────────────────────────────────────────────────────────────────────────

def run_chandelier(
    prices: dict[str, pd.DataFrame],
    reports: list[tuple[dt.date, str, str, int]],
    calendar: list[dt.date],
    label: str,
    ticker_reports: dict[str, list[dict]] | None = None,
    record_full_trades: bool = False,
) -> dict:
    """
    진입: 단독 커버 포함 즉시 진입 (v8: 컨센서스 게이트 제거)
    청산: close < (highest_high_since_entry - ATR(42) × 5)
    Chandelier Exit (Le Beau) — 문헌 표준값 ATR×5
    """
    START_CAPITAL = 100_000_000
    cash = float(START_CAPITAL)
    positions: dict[str, dict] = {}
    nav_series: list[tuple[str, float]] = []
    trades: list[dict] = []
    pending_exits: set[str] = set()

    pending_entries = build_pending_entries(reports, calendar, consensus_only=False, prices=prices)

    for day in calendar:
        day_ts = pd.Timestamp(day)
        cash *= (1 + CASH_YIELD_DAILY)  # v18: 유휴 현금 일복리 이자 (연 3% MMF 프록시)
        cash += liquidate_unquoted(positions, prices, day, trades, ticker_reports, record_full_trades,
                                   pending_exits)

        # Execute pending exits
        to_exit = [t for t in sorted(pending_exits) if t in positions]
        for ticker in to_exit:
            pos = positions[ticker]
            q = _get_quote(prices, ticker, day)
            if q is None or float(q["open"]) <= 0:
                continue
            exit_price = float(q["open"])
            cash += pos["shares"] * exit_price * _fx(pos.get("market", "KR"), day) * (1 - COST_PER_SIDE)
            trades.append(_close_trade(ticker, pos, day, exit_price, "chandelier_ATR5",
                                       ticker_reports, record_full_trades, None))
            del positions[ticker]
            pending_exits.discard(ticker)

        # Execute pending entries
        if day in pending_entries:
            nav_now = cash + sum(p["shares"] * p["last_close"] * p.get("fx", 1.0) for p in positions.values())
            slots = MAX_POSITIONS - len(positions)
            candidates = list({t: (t, s, nc) for t, s, nc in pending_entries[day] if t not in positions}.values())
            for ticker, source, n_clubs in candidates[:slots]:
                pos, cash = _try_enter(ticker, source, n_clubs, day, prices, positions, cash, nav_now, ticker_reports)
                if pos is not None:
                    atr_val = asof_col(prices[ticker], "atr", day - dt.timedelta(days=1))
                    stop = pos["entry_price"] - CHANDELIER_ATR_MULT * atr_val if atr_val else pos["entry_price"] * 0.75
                    pos["stop"] = stop
                    positions[ticker] = pos

        # Update positions and check chandelier stop
        for ticker, pos in list(positions.items()):
            df = prices.get(ticker)
            if df is None or not _has_day(df, day_ts):
                continue
            close = _px(df, day_ts, "close")
            pos["last_close"] = close
            pos["fx"] = _fx(pos.get("market", "KR"), day)
            pos["highest"] = max(pos.get("highest", close), close)
            atr_val = asof_col(df, "atr", day)
            if atr_val:
                new_stop = pos["highest"] - CHANDELIER_ATR_MULT * atr_val
                pos["stop"] = max(pos.get("stop", 0.0), new_stop)
            if pos.get("stop") and close < pos["stop"] and ticker not in pending_exits:
                pending_exits.add(ticker)

        nav = cash + sum(p["shares"] * p["last_close"] * p.get("fx", 1.0) for p in positions.values())
        nav_series.append((day.isoformat(), nav))

    last_day = calendar[-1]
    for ticker, pos in list(positions.items()):
        trades.append(_close_trade(ticker, pos, last_day, pos["last_close"], "데이터_종료_미청산",
                                   ticker_reports, record_full_trades, None))

    return _compute_result(nav_series, trades, START_CAPITAL, label, open_positions=positions)


# ──────────────────────────────────────────────────────────────────────────────
# Chandelier parametric runner (for Optuna tuning)
# ──────────────────────────────────────────────────────────────────────────────

def run_chandelier_parametric(
    prices: dict[str, pd.DataFrame],
    reports: list[tuple[dt.date, str, str, int]],
    calendar: list[dt.date],
    label: str,
    atr_period: int,
    atr_mult: float,
    max_positions: int,
    ticker_reports: dict[str, list[dict]] | None = None,
    record_full_trades: bool = False,
) -> dict:
    """Chandelier with configurable ATR period, multiplier, and max positions."""
    START_CAPITAL = 100_000_000
    cash = float(START_CAPITAL)
    positions: dict[str, dict] = {}
    nav_series: list[tuple[str, float]] = []
    trades: list[dict] = []
    pending_exits: set[str] = set()

    pending_entries = build_pending_entries(reports, calendar, consensus_only=False, prices=prices)

    for day in calendar:
        day_ts = pd.Timestamp(day)
        cash *= (1 + CASH_YIELD_DAILY)  # v18: 유휴 현금 일복리 이자 (연 3% MMF 프록시)
        cash += liquidate_unquoted(positions, prices, day, trades, ticker_reports, record_full_trades,
                                   pending_exits)

        to_exit = [t for t in sorted(pending_exits) if t in positions]
        for ticker in to_exit:
            pos = positions[ticker]
            q = _get_quote(prices, ticker, day)
            if q is None or float(q["open"]) <= 0:
                continue
            exit_price = float(q["open"])
            cash += pos["shares"] * exit_price * _fx(pos.get("market", "KR"), day) * (1 - COST_PER_SIDE)
            trades.append(_close_trade(ticker, pos, day, exit_price, f"chandelier_ATR{atr_mult}",
                                       ticker_reports, record_full_trades, None))
            del positions[ticker]
            pending_exits.discard(ticker)

        if day in pending_entries:
            nav_now = cash + sum(p["shares"] * p["last_close"] * p.get("fx", 1.0) for p in positions.values())
            slots = max_positions - len(positions)
            candidates = list({t: (t, s, nc) for t, s, nc in pending_entries[day] if t not in positions}.values())
            for ticker, source, n_clubs in candidates[:slots]:
                pos, cash = _try_enter(ticker, source, n_clubs, day, prices, positions, cash, nav_now, ticker_reports)
                if pos is not None:
                    df = prices[ticker]
                    atr_val = asof_col(df, _atr_name(df, atr_period), day - dt.timedelta(days=1))

                    stop = pos["entry_price"] - atr_mult * atr_val if atr_val else pos["entry_price"] * 0.75
                    pos["stop"] = stop
                    positions[ticker] = pos

        for ticker, pos in list(positions.items()):
            df = prices.get(ticker)
            if df is None or not _has_day(df, day_ts):
                continue
            close = _px(df, day_ts, "close")
            pos["last_close"] = close
            pos["fx"] = _fx(pos.get("market", "KR"), day)
            pos["highest"] = max(pos.get("highest", close), close)
            atr_val = asof_col(df, _atr_name(df, atr_period), day)

            if atr_val:
                new_stop = pos["highest"] - atr_mult * atr_val
                pos["stop"] = max(pos.get("stop", 0.0), new_stop)
            if pos.get("stop") and close < pos["stop"] and ticker not in pending_exits:
                pending_exits.add(ticker)

        nav = cash + sum(p["shares"] * p["last_close"] * p.get("fx", 1.0) for p in positions.values())
        nav_series.append((day.isoformat(), nav))

    last_day = calendar[-1]
    for ticker, pos in list(positions.items()):
        trades.append(_close_trade(ticker, pos, last_day, pos["last_close"], "데이터_종료_미청산",
                                   ticker_reports, record_full_trades, None))

    return _compute_result(nav_series, trades, START_CAPITAL, label, open_positions=positions)


# ──────────────────────────────────────────────────────────────────────────────
# Optuna robust optimization for chandelier family
# Search space: ATR period {20,42,63}, ATR mult [2.5,7], max_positions {10,20,30}
# Objective: evaluated on IS only, 2-fold (2020-21, 2022-23)
#   = min(fold1_sharpe, fold2_sharpe) − 0.1 × |fold1_sharpe − fold2_sharpe|
# ~120 trials, TPE, fixed seed.
# OOS evaluated ONCE after best params selected.
# ──────────────────────────────────────────────────────────────────────────────

OPTUNA_N_TRIALS = 120
OPTUNA_SEED = 42
# IS folds
IS_FOLD1_START = dt.date(2020, 1, 1)
IS_FOLD1_END   = dt.date(2021, 12, 31)
IS_FOLD2_START = dt.date(2022, 1, 1)
IS_FOLD2_END   = dt.date(2023, 12, 31)

# The D+ parameters are chosen once on in-sample data (which ends 2023-12-31) and committed here, so every
# daily run uses the same rule. `backtest_momentum.py --retune` searches again and rewrites the file.
# A disk cache keyed on the data missed whenever an adjusted price moved, and the 120-trial search then
# ran again (75-105s) and could land on different parameters (max_positions 20 one run, 30 the next).
CHANDELIER_PARAMS_PATH = Path(__file__).with_name("chandelier_params.json")
S_WEIGHTS_CACHE_PATH = GOLD_CACHE / "s_weights_cache.pkl"
# Bump when _msharpe_weights logic changes
S_WEIGHTS_CODE_TAG = "s_v2-monthly-inputs"
FORCE_RETUNE = False  # set by --retune CLI flag


def _dataset_fingerprint(
    prices: dict[str, pd.DataFrame],
    reports: list[tuple[dt.date, str, str, int]],
    calendar: list[dt.date],
    *, through: dt.date | None = None,
) -> str:
    """SHA-256 over every input that can influence backtest results:
    report stream, calendar span, raw OHLCV of every ticker, and USDKRW."""
    h = hashlib.sha256()
    # Strategy accounting changes invalidate tuning/rebalance caches even on identical market data.
    h.update(b"execution-v2-prior-close-entry-atr\n")
    reports = [r for r in reports if through is None or r[0] <= through]
    calendar = [d for d in calendar if through is None or d <= through]
    tickers = {r[1] for r in reports}
    for rdate, ticker, source, n_clubs in reports:
        h.update(f"{rdate.isoformat()}|{ticker}|{source}|{n_clubs}\n".encode())
    h.update(f"cal|{calendar[0].isoformat()}|{calendar[-1].isoformat()}|{len(calendar)}\n".encode())
    for tk in sorted(prices):
        if through is not None and tk not in tickers:
            continue
        df = prices[tk] if through is None else prices[tk].loc[:pd.Timestamp(through)]
        h.update(tk.encode())
        h.update(df.index.values.tobytes())
        for col in ("open", "high", "low", "close", "volume"):
            if col in df.columns:
                h.update(np.ascontiguousarray(df[col].to_numpy()).tobytes())
    if fx._USDKRW is not None:
        rates = fx._USDKRW if through is None else fx._USDKRW.loc[:pd.Timestamp(through)]
        h.update(rates.index.values.tobytes())
        h.update(np.ascontiguousarray(rates.to_numpy()).tobytes())
    return h.hexdigest()


def _research_code_fingerprint() -> str:
    """What a cached monthly weight depends on besides its returns matrix (whose hash keys each month):
    the optimiser's code, its bounds and the numerical libraries. Editing anything else in the engine no
    longer recomputes every month (48s)."""
    import inspect
    h = hashlib.sha256(S_WEIGHTS_CODE_TAG.encode())
    h.update(inspect.getsource(_msharpe_weights).encode())
    h.update(repr((S_MAX_WEIGHT, S_SHRINK_LAMBDA)).encode())
    for package in ("numpy", "pandas", "scipy", "scikit-learn"):
        h.update(f"{package}:{version(package)}".encode())
    return h.hexdigest()

def _chandelier_fold_sharpe(
    nav_df: pd.Series,
    fold_start: dt.date,
    fold_end: dt.date,
) -> float:
    mask = (nav_df.index.date >= fold_start) & (nav_df.index.date <= fold_end)
    sub = nav_df[mask]
    if len(sub) < 20:
        return -9.0
    value = excess_sharpe(sub)  # 수치적 0 분산은 None — Inf 샤프가 목적함수를 오염시키지 않게
    return -9.0 if value is None else value


def _search_chandelier_params(prices, reports, is_calendar, ticker_reports) -> dict:
    """The 120-trial TPE search on in-sample data only. Run by --retune, never by the daily refresh."""
    import optuna
    optuna.logging.set_verbosity(optuna.logging.WARNING)

    def objective(trial: "optuna.Trial") -> float:
        atr_period = trial.suggest_categorical("atr_period", [20, 42, 63])
        # Discretised grid: step=0.25 → values land on {2.50, 2.75, 3.00, …, 7.00}
        atr_mult = trial.suggest_float("atr_mult", 2.5, 7.0, step=0.25)
        max_pos = trial.suggest_categorical("max_positions", [10, 20, 30])
        nav_df = run_chandelier_parametric(
            prices, reports, is_calendar, "optuna_trial",
            atr_period=atr_period, atr_mult=atr_mult, max_positions=max_pos,
            ticker_reports=ticker_reports, record_full_trades=False,
        )["nav_df"]
        s1 = _chandelier_fold_sharpe(nav_df, IS_FOLD1_START, IS_FOLD1_END)
        s2 = _chandelier_fold_sharpe(nav_df, IS_FOLD2_START, IS_FOLD2_END)
        # Objective: worst-fold sharpe with instability penalty
        return min(s1, s2) - 0.1 * abs(s1 - s2)

    study = optuna.create_study(direction="maximize", sampler=optuna.samplers.TPESampler(seed=OPTUNA_SEED))
    print(f"  Running Optuna ({OPTUNA_N_TRIALS} trials)...", flush=True)
    study.optimize(objective, n_trials=OPTUNA_N_TRIALS, show_progress_bar=False)
    best = {k: (round(v, 2) if isinstance(v, float) else v) for k, v in study.best_params.items()}
    is_nav = run_chandelier_parametric(
        prices, reports, is_calendar, "D+_optuna_IS",
        atr_period=best["atr_period"], atr_mult=best["atr_mult"], max_positions=best["max_positions"],
        ticker_reports=ticker_reports, record_full_trades=False,
    )["nav_df"]
    return {
        "best_params": best,
        "best_objective": round(study.best_value, 4),
        "fold1_sharpe": round(_chandelier_fold_sharpe(is_nav, IS_FOLD1_START, IS_FOLD1_END), 3),
        "fold2_sharpe": round(_chandelier_fold_sharpe(is_nav, IS_FOLD2_START, IS_FOLD2_END), 3),
        "tuned_on": dt.date.today().isoformat(),
    }


def run_optuna_chandelier(
    prices: dict[str, pd.DataFrame],
    reports: list[tuple[dt.date, str, str, int]],
    calendar: list[dt.date],
    ticker_reports: dict[str, list[dict]] | None = None,
) -> dict:
    """D+ chandelier with the committed in-sample parameters (chandelier_params.json); --retune re-searches."""
    if FORCE_RETUNE or not CHANDELIER_PARAMS_PATH.exists():
        is_calendar = [d for d in calendar if IS_FOLD1_START <= d <= IS_FOLD2_END]
        tuned = _search_chandelier_params(prices, reports, is_calendar, ticker_reports)
        CHANDELIER_PARAMS_PATH.write_text(json.dumps(tuned, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"  Wrote {CHANDELIER_PARAMS_PATH.name}: {tuned['best_params']}", flush=True)
    tuned = json.loads(CHANDELIER_PARAMS_PATH.read_text(encoding="utf-8"))
    best = tuned["best_params"]
    fold1_sharpe, fold2_sharpe = tuned["fold1_sharpe"], tuned["fold2_sharpe"]

    # Evaluate ONCE on OOS (untouched)
    # Need to run full sim from start to get correct positions for OOS equity
    full_result = run_chandelier_parametric(
        prices, reports, calendar, "D+_chandelier_optuna",
        atr_period=best["atr_period"], atr_mult=best["atr_mult"],
        max_positions=best["max_positions"],
        ticker_reports=ticker_reports, record_full_trades=True,
    )
    oos_sharpe_val = full_result.get("out_of_sample", {}).get("sharpe")
    is_sharpe_val  = full_result.get("in_sample", {}).get("sharpe")

    print(f"  D+ Optuna: IS sharpe={is_sharpe_val}  fold1={fold1_sharpe:.2f}  fold2={fold2_sharpe:.2f}  OOS sharpe={oos_sharpe_val}", flush=True)

    full_result["optuna_meta"] = {
        "best_params": best,
        "best_objective": tuned["best_objective"],
        "fold1_sharpe": fold1_sharpe,
        "fold2_sharpe": fold2_sharpe,
        "tuned_on": tuned["tuned_on"],
        "n_trials": OPTUNA_N_TRIALS,
        "search_space": {
            "atr_period": [20, 42, 63],
            "atr_mult": {"min": 2.5, "max": 7.0, "step": 0.25},
            "max_positions": [10, 20, 30],
        },
        "methodology": (
            "IS 2-폴드 (2020-21, 2022-23), 목적함수 = min(fold1, fold2) − 0.1×|fold1−fold2|. "
            f"TPE sampler, seed={OPTUNA_SEED}, {OPTUNA_N_TRIALS} trials. OOS는 1회만 평가. "
            "탐색공간 이산화: atr_mult step=0.25 (2-decimal grid). 파라미터 소수점 2자리 반올림."
        ),
    }
    return full_result


# ──────────────────────────────────────────────────────────────────────────────
# Strategy P: 딥바이 샹들리에 하이브리드
# Entry = G 딥바이 (price falls ≥20% below publication-day close within 6mo).
# Scale-in = ONE add-on buy (same 5% slot size) if price falls another 10% below
#   the first entry price WHILE the 6-month thesis window is still open.
#   Combined into a single position with averaged cost; stop tracked from combined
#   highest-high.
# Exit = Optuna-tuned chandelier ATR trailing stop only (no profit cap).
#   Uses D+ Optuna best params if available at runtime; otherwise falls back to
#   ATR(42)×5 (D default).
# Reference: 딥바이 진입은 좋았으나 청산이 큰 winner를 못 먹었다 → trailing stop
#   only, no target cap.
# ──────────────────────────────────────────────────────────────────────────────

# P strategy params
P_DIP_THRESHOLD      = 0.20    # ≥20% below pub-day close → first entry
P_ADDON_DROP         = 0.10    # additional 10% below first entry → scale-in
P_DIP_WINDOW_DAYS    = 180     # 6-month watch window from report date
P_ATR_MULT_DEFAULT   = 5.0     # fallback ATR mult if Optuna result not available


def run_deepbuy_chandelier(
    prices: dict[str, pd.DataFrame],
    reports: list[tuple[dt.date, str, str, int]],
    calendar: list[dt.date],
    label: str,
    ticker_reports: dict[str, list[dict]] | None = None,
    record_full_trades: bool = False,
    atr_mult: float = P_ATR_MULT_DEFAULT,
    max_positions: int = MAX_POSITIONS,
) -> dict:
    """
    P 딥바이 샹들리에 하이브리드.

    진입: 발간일 종가 대비 ≥20% 하락 (6개월 내), 익일 시가 매수 (5% 슬롯).
    추가매수: 최초 진입가 대비 추가 10% 하락이 발생하면 동일 슬롯에 5% 1회 추가.
      → 평균 단가 재계산, 포지션 합산. 6개월 thesis 창 내에서만 허용.
    청산: 최고점 기준 ATR 트레일링 스탑 (D+ Optuna 파라미터, 기본 ATR42×5).
      타겟가 캡 없음 — winner를 충분히 보유.
    생존 편향 주석: 프라이스 파일이 존재하는 종목만 유니버스에 포함됨.
    """
    START_CAPITAL = 100_000_000
    cash = float(START_CAPITAL)
    positions: dict[str, dict] = {}
    nav_series: list[tuple[str, float]] = []
    trades: list[dict] = []
    pending_exits: set[str] = set()

    # Build per-ticker dip-watch queue (same structure as G)
    dip_watch: dict[str, list[dict]] = {}
    for rdate, ticker, source, n_clubs in reports:
        if rdate < SIM_START - dt.timedelta(days=P_DIP_WINDOW_DAYS):
            continue
        df = prices.get(ticker)
        if df is None:
            continue
        pub_close = asof_col(df, "close", rdate)
        if pub_close <= 0:
            continue
        tr_list = (ticker_reports or {}).get(ticker, [])
        past_tr = [x for x in tr_list if x["report_date"] <= rdate]
        dn = past_tr[-1]["display_name"] if past_tr else ticker
        market = past_tr[0].get("market", "KR") if past_tr else "KR"
        dip_watch.setdefault(ticker, []).append({
            "report_date": rdate,
            "pub_close": pub_close,
            "expire_date": rdate + dt.timedelta(days=P_DIP_WINDOW_DAYS),
            "display_name": dn,
            "n_clubs": n_clubs,
            "source": source,
            "market": market,
        })

    # Only tickers with a watch open today (report_date <= day <= expire_date) can trigger; walk those,
    # in dip_watch order, instead of every watched ticker every day.
    watch_order = {t: i for i, t in enumerate(dip_watch)}
    watch_starts = sorted(((w["report_date"], w["expire_date"], t) for t, ws in dip_watch.items() for w in ws),
                          key=lambda x: x[0])
    next_watch = 0
    watch_ends: list[tuple[dt.date, int, str]] = []
    open_watches: dict[str, int] = {}

    # dip_entry_queue: (ticker, watch) pairs detected at close, filled at next open
    dip_entry_queue: list[tuple[str, dict]] = []
    # addon_queue: tickers where scale-in was triggered at close, filled at next open
    addon_queue: list[str] = []

    for day in calendar:
        day_ts = pd.Timestamp(day)
        cash *= (1 + CASH_YIELD_DAILY)  # v18: 유휴 현금 일복리 이자 (연 3% MMF 프록시)
        cash += liquidate_unquoted(positions, prices, day, trades, ticker_reports, record_full_trades,
                                   pending_exits)

        # ── Open-of-day: execute exits ─────────────────────────────────────
        to_exit = [t for t in sorted(pending_exits) if t in positions]
        for ticker in to_exit:
            pos = positions[ticker]
            q = _get_quote(prices, ticker, day)
            if q is None or float(q["open"]) <= 0:
                continue
            exit_price = float(q["open"])
            cash += pos["shares"] * exit_price * _fx(pos.get("market", "KR"), day) * (1 - COST_PER_SIDE)
            trades.append(_close_trade(ticker, pos, day, exit_price,
                                       f"p_chandelier_ATR{atr_mult}",
                                       ticker_reports, record_full_trades, None))
            del positions[ticker]
            pending_exits.discard(ticker)

        # ── Open-of-day: execute deferred scale-in add-ons ─────────────────
        if addon_queue:
            nav_now = cash + sum(p["shares"] * p["last_close"] * p.get("fx", 1.0) for p in positions.values())
            for ticker in addon_queue:
                pos = positions.get(ticker)
                if pos is None:
                    continue
                df = prices.get(ticker)
                if df is None or not _has_day(df, day_ts):
                    continue
                addon_price = _px(df, day_ts, "open")
                if addon_price <= 0:
                    continue
                addon_budget = min(nav_now * POSITION_WEIGHT, cash)
                if addon_budget < nav_now * POSITION_WEIGHT * 0.5:
                    continue
                # v19 FX: KRW budget / (USD price × USDKRW) for US positions
                addon_fx = _fx(pos.get("market", "KR"), day)
                addon_shares = addon_budget * (1 - COST_PER_SIDE) / (addon_price * addon_fx)
                cash -= addon_budget
                # Merge into existing position: weighted avg entry, combined shares/cost
                old_shares = pos["shares"]
                old_cost   = pos["cost"]
                new_shares = old_shares + addon_shares
                new_cost   = old_cost + addon_budget
                avg_entry  = (old_shares * pos["entry_price"] + addon_shares * addon_price) / new_shares
                pos["shares"]      = new_shares
                pos["cost"]        = new_cost
                pos["entry_price"] = avg_entry   # blended avg for P&L tracking
                # Stop is reset from combined highest-high (already tracked)
                atr_val = asof_col(df, "atr", day - dt.timedelta(days=1))
                if atr_val:
                    new_stop = pos["highest"] - atr_mult * atr_val
                    pos["stop"] = max(pos.get("stop", 0.0), new_stop)
            addon_queue = []

        # ── Open-of-day: execute new dip entries queued from previous close ─
        if dip_entry_queue:
            nav_now = cash + sum(p["shares"] * p["last_close"] * p.get("fx", 1.0) for p in positions.values())
            slots = max_positions - len(positions)
            for ticker, watch in dip_entry_queue[:slots]:
                if ticker in positions:
                    continue
                df = prices.get(ticker)
                if df is None or not _has_day(df, day_ts):
                    continue
                entry_price = _px(df, day_ts, "open")
                if entry_price <= 0:
                    continue
                budget = min(nav_now * POSITION_WEIGHT, cash)
                if budget < nav_now * POSITION_WEIGHT * 0.5:
                    continue
                shares = budget * (1 - COST_PER_SIDE) / (entry_price * _fx(watch["market"], day))
                cash -= budget
                atr_val = asof_col(df, "atr", day - dt.timedelta(days=1))
                stop = entry_price - atr_mult * atr_val if atr_val else entry_price * 0.75
                positions[ticker] = {
                    "shares": shares,
                    "entry_price": entry_price,
                    "entry_date": day,
                    "cost": budget,
                    "last_close": entry_price,
                    "highest": entry_price,
                    "stop": stop,
                    "source": watch["source"],
                    "n_clubs": watch["n_clubs"],
                    "display_name": watch["display_name"],
                    "market": watch["market"],
                    "target_price": None,
                    "addon_done": False,
                    "addon_trigger": entry_price * (1 - P_ADDON_DROP),
                    "thesis_expire": watch["expire_date"],
                    "first_entry_price": entry_price,
                    "entry_reason": (
                        f"발간일({watch['report_date'].isoformat()}) 종가 대비 "
                        f"−{int(P_DIP_THRESHOLD * 100)}% 하락 도달 → 익일 시가 진입 "
                        f"(딥바이; 추가 −{int(P_ADDON_DROP * 100)}% 시 1회 스케일인)"
                    ),
                }
            dip_entry_queue = []

        # ── End-of-day: scan dip-watch for new first-entry triggers ────────
        new_dip_entries: list[tuple[str, dict]] = []
        while next_watch < len(watch_starts) and watch_starts[next_watch][0] <= day:
            _, expires, t = watch_starts[next_watch]
            next_watch += 1
            heapq.heappush(watch_ends, (expires, watch_order[t], t))
            open_watches[t] = open_watches.get(t, 0) + 1
        while watch_ends and watch_ends[0][0] < day:
            t = heapq.heappop(watch_ends)[2]
            open_watches[t] -= 1
            if not open_watches[t]:
                del open_watches[t]
        for ticker in sorted(open_watches, key=watch_order.__getitem__):
            watches = dip_watch[ticker]
            if ticker in positions:
                continue
            df = prices.get(ticker)
            if df is None or not _has_day(df, day_ts):
                continue
            close_today = _px(df, day_ts, "close")
            for watch in watches:
                if day < watch["report_date"] or day > watch["expire_date"]:
                    continue
                dip_level = watch["pub_close"] * (1 - P_DIP_THRESHOLD)
                if close_today <= dip_level:
                    new_dip_entries.append((ticker, watch))
                    break
        dip_entry_queue = new_dip_entries

        # ── End-of-day: update positions, check chandelier stop + scale-in ─
        new_addon: list[str] = []
        for ticker, pos in list(positions.items()):
            df = prices.get(ticker)
            if df is None or not _has_day(df, day_ts):
                continue
            close = _px(df, day_ts, "close")
            pos["last_close"] = close
            pos["fx"] = _fx(pos.get("market", "KR"), day)
            pos["highest"] = max(pos.get("highest", close), close)

            # Ratchet chandelier stop from highest-high
            atr_val = asof_col(df, "atr", day)
            if atr_val:
                new_stop = pos["highest"] - atr_mult * atr_val
                pos["stop"] = max(pos.get("stop", 0.0), new_stop)

            # Chandelier stop breach → exit at next open
            if pos.get("stop") and close < pos["stop"] and ticker not in pending_exits:
                pending_exits.add(ticker)
                continue

            # Scale-in trigger: price drops P_ADDON_DROP below first entry,
            # thesis window still open, add-on not yet done.
            if (not pos.get("addon_done")
                    and close <= pos.get("addon_trigger", 0.0)
                    and day <= pos.get("thesis_expire", day - dt.timedelta(days=1))):
                pos["addon_done"] = True   # mark immediately to prevent re-trigger
                new_addon.append(ticker)

        addon_queue = new_addon

        nav = cash + sum(p["shares"] * p["last_close"] * p.get("fx", 1.0) for p in positions.values())
        nav_series.append((day.isoformat(), nav))

    # Force-close remaining at last bar
    last_day = calendar[-1]
    for ticker, pos in list(positions.items()):
        trades.append(_close_trade(ticker, pos, last_day, pos["last_close"], "데이터_종료_미청산",
                                   ticker_reports, record_full_trades, None))

    return _compute_result(nav_series, trades, START_CAPITAL, label, open_positions=positions)


# ──────────────────────────────────────────────────────────────────────────────
# Strategy S: 포트폴리오 최적화 (월간 리밸런스)
#
# 유니버스: 18개월 유효 활성 종목 (buy report within 18mo).
# 가격 데이터: trailing 252d daily returns (점-in-time).
# S_msharpe — max-Sharpe: mean-variance, LedoitWolf 수축
#   (sklearn if available, else λ=0.3 diagonal shrinkage), long-only w≤15%
#
# 월 리밸런스: 월말 종가로 가중치 계산, 다음 거래일 시가 체결.
# 비용: 전체 NAV × 총 턴오버 × 편도 비용.
# ──────────────────────────────────────────────────────────────────────────────

S_UNIVERSE_MONTHS   = 18
S_LOOKBACK_DAYS     = 252
S_MIN_STOCKS        = 3      # minimum stocks to run optimisation
S_MAX_WEIGHT        = 0.15   # max weight per stock
S_SHRINK_LAMBDA     = 0.3    # simple shrinkage fallback


def _msharpe_weights(ret_df: pd.DataFrame) -> dict[str, float]:
    """
    Maximum Sharpe weights via mean-variance optimisation.
    Covariance: LedoitWolf (sklearn) or simple shrinkage (λ=0.3).
    Long-only, w ≤ 15%, solved with scipy.optimize.minimize.
    """
    import numpy as np
    from scipy.optimize import minimize

    tickers = list(ret_df.columns)
    n = len(tickers)
    mu = ret_df.mean().values * 252  # annualised

    try:
        from sklearn.covariance import LedoitWolf  # type: ignore
        lw = LedoitWolf().fit(ret_df.values)
        cov = lw.covariance_ * 252
    except Exception:
        raw_cov = ret_df.cov().values * 252
        cov = (1 - S_SHRINK_LAMBDA) * raw_cov + S_SHRINK_LAMBDA * np.diag(np.diag(raw_cov))

    w0 = np.ones(n) / n
    bounds = [(0.0, S_MAX_WEIGHT)] * n
    constraints = [{"type": "eq", "fun": lambda w: np.sum(w) - 1.0}]

    def neg_sharpe(w: "np.ndarray") -> float:
        port_ret = float(w @ mu)
        port_var = float(w @ cov @ w)
        if port_var <= 0:
            return 1e9
        return -port_ret / (port_var ** 0.5)

    try:
        res = minimize(neg_sharpe, w0, method="SLSQP", bounds=bounds, constraints=constraints,
                       options={"maxiter": 500, "ftol": 1e-9})
        if res.success:
            w_opt = np.maximum(res.x, 0.0)
            total = w_opt.sum()
            if total > 0:
                w_opt /= total
                return {t: float(w_opt[i]) for i, t in enumerate(tickers)}
    except Exception:
        pass
    return {t: 1.0 / n for t in tickers}


def _month_returns_reference(prices: dict[str, pd.DataFrame], tickers: list[str],
                             lookback_start: dt.date, day_ts: pd.Timestamp) -> pd.DataFrame:
    """A month's return matrix built ticker by ticker: the definition _ReturnPanel.month reproduces."""
    ret_cols: dict[str, pd.Series] = {}
    for ticker in tickers:
        df = prices[ticker]
        sub = df.loc[(df.index >= pd.Timestamp(lookback_start)) & (df.index <= day_ts), "close"]
        if len(sub) >= 30:
            ret_cols[ticker] = sub.pct_change().dropna()
    return pd.DataFrame(ret_cols).dropna(how="any")


class _ReturnPanel:
    """Every ticker's own close-to-close returns in one matrix, cut per month-end.

    month() equals _month_returns_reference (same columns, dates and float64 values, so the weight-cache
    hash is unchanged): a ticker's first bar inside the window has no return, and only dates on which every
    selected ticker has one are kept. A missing close would let pct_change's padding reach across the
    window's start, so a panel with one falls back to the reference construction.
    """

    def __init__(self, prices: dict[str, pd.DataFrame], tickers: list[str]) -> None:
        self.prices = prices
        self.exact = not any(prices[t]["close"].isna().any() for t in tickers)
        self.bars = {t: prices[t].index.values.view("i8") for t in tickers}
        self.days = np.unique(np.concatenate(list(self.bars.values()))) if tickers else np.array([], "i8")
        self.col = {t: j for j, t in enumerate(tickers)}
        self.ret = np.full((len(self.days), len(tickers)), np.nan)
        if self.exact:
            for t, j in self.col.items():
                self.ret[np.searchsorted(self.days, self.bars[t]), j] = prices[t]["close"].pct_change().to_numpy()

    def month(self, tickers: list[str], lookback_start: dt.date, day_ts: pd.Timestamp) -> pd.DataFrame:
        if not self.exact:
            return _month_returns_reference(self.prices, tickers, lookback_start, day_ts)
        lo, hi = pd.Timestamp(lookback_start).value, day_ts.value
        r0, r1 = np.searchsorted(self.days, lo, "left"), np.searchsorted(self.days, hi, "right")
        cols, firsts = [], []
        for t in tickers:
            bars = self.bars[t]
            a, b = np.searchsorted(bars, lo, "left"), np.searchsorted(bars, hi, "right")
            if b - a >= 30:
                cols.append(t)
                firsts.append(np.searchsorted(self.days, bars[a]) - r0)
        if not cols:
            return pd.DataFrame()
        block = self.ret[r0:r1][:, [self.col[t] for t in cols]]
        block[firsts, np.arange(len(cols))] = np.nan
        keep = ~np.isnan(block).any(axis=1)
        return pd.DataFrame(block[keep], index=pd.DatetimeIndex(self.days[r0:r1][keep]), columns=cols)


def run_portfolio_opt(
    prices: dict[str, pd.DataFrame],
    reports: list[tuple[dt.date, str, str, int]],
    calendar: list[dt.date],
    label: str,
    variant: str = "msharpe",
    ticker_reports: dict[str, list[dict]] | None = None,
    record_full_trades: bool = False,
    weight_schedule: dict[dt.date, dict[str, float]] | None = None,
    weights_memo: dict[str, dict[str, float] | None] | None = None,
) -> dict:
    """
    S 포트폴리오 최적화 (월간 리밸런스): max-Sharpe 가중치.
    유니버스: 18개월 내 buy report 종목.
    Trailing 252d 일별 수익률로 가중치 계산.
    월말 신호 → 다음 거래일 시가 체결.
    비용: 총 NAV × 턴오버 × 편도 비용.

    weights_memo (perf cache): {month_end_iso:input_hash → filtered target_weights | None}.
    가중치는 그 달 수익률 행렬의 순수 함수 — 같은 행렬이면 캐시 재생이 재계산과 결과 동일.
    None = 해당 월말에 가중치 미산출(유니버스 부족/실패) 기록.
    weight_schedule: {월말일 → {티커: 비중}}을 주면 최적화 대신 그 비중으로 같은 체결 규칙을 돈다
    (체결·환산 회계를 고정 비중으로 검증하는 테스트용).
    """
    # 의존성 누락은 즉시 크게 실패 (과거 버그: scipy 미설치 시 월별 except가 ImportError를 삼켜
    # NAV 1.0 평탄·거래 0건의 "유령 전략"이 조용히 출력되었다). 찾기만 하고 불러오지는 않는다: 캐시된 달은
    # 최적화를 돌리지 않으므로 0.5s 걸리는 import를 아낀다.
    import importlib.util
    try:
        found = importlib.util.find_spec("scipy.optimize") is not None
    except ImportError:
        found = False
    if not found:
        raise RuntimeError(f"S({variant}) 전략은 scipy가 필요합니다: scipy.optimize 없음")

    START_CAPITAL = 100_000_000
    cash = float(START_CAPITAL)
    positions: dict[str, dict] = {}   # ticker -> {shares, entry_price, cost, last_close, entry_date, ...}
    nav_series: list[tuple[str, float]] = []
    trades: list[dict] = []

    # Build per-ticker valid date ranges
    ticker_valid: dict[str, list[tuple[dt.date, dt.date]]] = {}
    for rdate, ticker, source, n_clubs in reports:
        expire = rdate + dt.timedelta(days=int(S_UNIVERSE_MONTHS * 30.44))
        ticker_valid.setdefault(ticker, []).append((rdate, expire))

    # Calendar helpers
    cal_s = pd.Series(calendar)
    month_ends: set[dt.date] = set(
        cal_s.groupby(cal_s.apply(lambda d: (d.year, d.month))).last().values
    )
    # Rebalance on the month's first day on which every market in the universe trades. The union
    # calendar's first day is often a KRX (or NYSE) holiday, and names without a bar that day were
    # simply left out of that month's book (17 of 84 months for KR names).
    sessions = [{d for t, f in prices.items() if (t.isdigit()) == is_kr for d in frame_dates(f)}
                for is_kr in (True, False)]
    sessions = [days for days in sessions if days]
    common = [d for d in calendar if all(d in days for days in sessions)] or list(calendar)
    common_s = pd.Series(common)
    month_firsts: set[dt.date] = set(
        common_s.groupby(common_s.apply(lambda d: (d.year, d.month))).first().values
    )

    # Target weights queue: computed at month-end, applied at the next rebalance day's open
    target_weights: dict[str, float] = {}   # ticker -> weight (from last month-end)
    panel = _ReturnPanel(prices, [t for t in ticker_valid if t in prices])

    for day in calendar:
        day_ts = pd.Timestamp(day)
        cash *= (1 + CASH_YIELD_DAILY)  # v18: 유휴 현금 일복리 이자 (연 3% MMF 프록시)
        cash += liquidate_unquoted(positions, prices, day, trades, ticker_reports, record_full_trades)

        # Month-first: execute rebalance
        if day in month_firsts and target_weights:
            nav_now = cash + sum(p["shares"] * p["last_close"] * p.get("fx", 1.0) for p in positions.values())
            if nav_now <= 0:
                nav_now = float(START_CAPITAL)

            new_positions: dict[str, dict] = {}
            new_cash = 0.0
            total_turnover = 0.0

            # Close positions not in new targets (or weight drops to 0)
            for ticker, pos in list(positions.items()):
                new_w = target_weights.get(ticker, 0.0)
                if new_w == 0.0:
                    q = _get_quote(prices, ticker, day)
                    exit_price = float(q["open"]) if (q is not None and float(q["open"]) > 0) else pos["last_close"]
                    _fx_s = _fx(pos.get("market", "KR"), day)
                    proceeds = pos["shares"] * exit_price * _fx_s * (1 - COST_PER_SIDE)
                    new_cash += proceeds
                    total_turnover += pos["shares"] * exit_price * _fx_s / nav_now
                    trades.append(_close_trade(ticker, pos, day, exit_price, "s_rebalance_exit",
                                               ticker_reports, record_full_trades, None))

            cash_after_close = cash + new_cash

            # Open / resize positions
            for ticker, w in target_weights.items():
                if w <= 0:
                    continue
                target_value = nav_now * w
                cur_pos = positions.get(ticker)
                # v20 FX fix: cur_value must be in KRW like target_value/nav_now.
                # 누락 시(v19 회귀) US 보유 포지션 가치가 ~1/1400로 과소평가되어
                # delta_value ≈ 전체 목표금액 → 매월 현금에서 목표금액을 재차 차감하면서
                # 기존 보유분 가치는 증발 → NAV가 0으로 수렴 (S 3종·V 패밀리 MDD −100%의 근본 원인).
                _cur_fx = _fx(cur_pos.get("market", "KR"), day) if cur_pos else 1.0
                cur_value = cur_pos["shares"] * cur_pos["last_close"] * _cur_fx if cur_pos else 0.0

                df = prices.get(ticker)
                if df is None or not _has_day(df, day_ts):
                    if cur_pos:
                        new_positions[ticker] = cur_pos
                    continue

                trade_price = _px(df, day_ts, "open")
                if trade_price <= 0:
                    if cur_pos:
                        new_positions[ticker] = cur_pos
                    continue

                delta_value = target_value - cur_value
                turnover_frac = abs(delta_value) / nav_now
                total_turnover += turnover_frac

                if cur_pos:
                    # v20: delta-only resize — 비용은 실제 체결된 델타에만 부과하고,
                    # 현금이 모자라면 그만큼만 산다 (현금 없이 주식이 생기는 유령 매수 금지).
                    fx_t = _fx(cur_pos.get("market", "KR"), day)
                    if delta_value < 0:
                        sell_value = min(-delta_value, cur_pos["shares"] * trade_price * fx_t)
                        sell_shares = sell_value / (trade_price * fx_t) if trade_price * fx_t > 0 else 0.0
                        if sell_shares > 0 and cur_pos["shares"] > 0:
                            proceeds = sell_shares * trade_price * fx_t * (1 - COST_PER_SIDE)
                            cash_after_close += proceeds
                            trades.append(_close_trade(ticker, cur_pos, day, trade_price,
                                                        "s_rebalance_trim",
                                                        ticker_reports, record_full_trades, None,
                                                        shares_override=sell_shares,
                                                        cost_override=cur_pos["cost"] * (sell_shares / cur_pos["shares"])))
                        new_shares = cur_pos["shares"] - sell_shares
                        _rem_frac = (new_shares / cur_pos["shares"]) if cur_pos["shares"] > 0 else 0.0
                        new_cost = cur_pos["cost"] * _rem_frac
                    else:
                        add_budget = min(delta_value, cash_after_close)
                        if add_budget < 0:
                            add_budget = 0.0
                        cash_after_close -= add_budget
                        add_shares = add_budget * (1 - COST_PER_SIDE) / (trade_price * fx_t)
                        new_shares = cur_pos["shares"] + add_shares
                        new_cost = cur_pos["cost"] + add_budget
                    if new_shares <= 0:
                        continue
                    new_positions[ticker] = {
                        "resized": True,
                        "shares": new_shares,
                        "entry_price": cur_pos["entry_price"],
                        "entry_date": cur_pos["entry_date"],
                        "cost": new_cost,
                        "last_close": trade_price,
                        "fx": fx_t,
                        "source": cur_pos["source"],
                        "n_clubs": cur_pos["n_clubs"],
                        "display_name": cur_pos["display_name"],
                        "market": cur_pos["market"],
                        "target_price": cur_pos.get("target_price"),
                        "entry_reason": f"{variant} 월간 리밸런스 — 목표비중 {w * 100:.1f}% 재조정 보유",
                    }
                else:
                    buy_budget = min(target_value, cash_after_close)
                    if buy_budget < target_value * 0.5:
                        continue
                    cash_after_close -= buy_budget
                    dn = ticker
                    mkt = "KR"
                    if ticker_reports:
                        tr_l = ticker_reports.get(ticker, [])
                        past = [r for r in tr_l if r["report_date"] <= day]
                        if past:
                            dn = past[-1]["display_name"]
                            mkt = past[0].get("market", "KR")
                    act_shares = buy_budget * (1 - COST_PER_SIDE) / (trade_price * _fx(mkt, day))
                    new_positions[ticker] = {
                        "shares": act_shares,
                        "entry_price": trade_price,
                        "entry_date": day,
                        "cost": buy_budget,
                        "last_close": trade_price,
                        "fx": _fx(mkt, day),
                        "source": "",
                        "n_clubs": 1,
                        "display_name": dn,
                        "market": mkt,
                        "target_price": None,
                        "entry_reason": f"{variant} 월간 리밸런스 — 목표비중 {w * 100:.1f}% 신규 편입 (18개월 유효 리포트 유니버스)",
                    }

            positions = new_positions
            cash = cash_after_close
            target_weights = {}

        # Update last_close
        for ticker, pos in positions.items():
            df = prices.get(ticker)
            if df is not None and _has_day(df, day_ts):
                pos["last_close"] = _px(df, day_ts, "close")
                pos["fx"] = _fx(pos.get("market", "KR"), day)

        # Month-end: compute new target weights (point-in-time signal)
        if day in month_ends and weight_schedule is not None:
            sched_w = weight_schedule.get(day)
            if sched_w:
                target_weights = {t: v for t, v in sched_w.items() if v > 0.001}
        elif day in month_ends:
            lookback_start = day - dt.timedelta(days=S_LOOKBACK_DAYS + 30)
            eligible = [ticker for ticker, ranges in ticker_valid.items()
                        if any(start <= day <= end for start, end in ranges)
                        and ticker in prices and _has_day(prices[ticker], day_ts)]
            ret_df = panel.month(eligible, lookback_start, day_ts)
            # Hash exactly what the optimiser sees, preserving column order.
            # New OOS bars leave historical months intact; historical corrections invalidate them.
            digest = hashlib.sha256(f"{variant}|{S_WEIGHTS_CODE_TAG}|{list(ret_df.columns)}".encode())
            digest.update(ret_df.index.values.tobytes())
            digest.update(np.ascontiguousarray(ret_df.to_numpy()).tobytes())
            mkey = f"{day.isoformat()}:{digest.hexdigest()}"
            if weights_memo is not None and mkey in weights_memo:
                computed = weights_memo[mkey]
            else:
                computed = None
                if len(ret_df) >= 20 and len(ret_df.columns) >= S_MIN_STOCKS:
                    try:
                        w_dict = _msharpe_weights(ret_df)
                        computed = {t: v for t, v in w_dict.items() if v > 0.001}
                    except Exception as e:
                        print(f"  S({variant}) weight computation failed on {day}: {e}", flush=True)
                if weights_memo is not None:
                    weights_memo[mkey] = computed
            if computed is not None:
                target_weights = dict(computed)

        nav = cash + sum(p["shares"] * p["last_close"] * p.get("fx", 1.0) for p in positions.values())
        nav_series.append((day.isoformat(), nav))

    # Force-close at end
    last_day = calendar[-1]
    for ticker, pos in list(positions.items()):
        trades.append(_close_trade(ticker, pos, last_day, pos["last_close"], "데이터_종료_미청산",
                                   ticker_reports, record_full_trades, None))

    # v15 sanity guard: a portfolio-opt run that never traded is a wiring bug, not a result
    if not trades:
        raise RuntimeError(
            f"S({variant}) 백테스트가 거래 0건으로 종료 — 가중치 계산이 매월 실패했을 가능성. "
            "로그의 'weight computation failed' 메시지를 확인하세요."
        )

    # v20 zero-NAV ghost guard: long-only(개별 비중 ≤15%, 무차입) 포트폴리오의 NAV는
    # 0 근처로 떨어질 수 없다 — 도달했다면 수익률이 아니라 회계 버그다
    # (예: v19 FX 누락 회귀 → S 3종 MDD −100% 유령). NaN NAV도 동일하게 즉시 실패.
    _nav_vals = [v for _, v in nav_series]
    if any((not math.isfinite(v)) or v <= 0 for v in _nav_vals):
        raise RuntimeError(
            f"S({variant}) NAV가 NaN/0 이하에 도달 — long-only 무차입 구조에서 불가능. "
            "리밸런스 회계(FX 환산·현금 차감)를 점검하세요."
        )
    _min_nav = min(_nav_vals)
    if _min_nav < START_CAPITAL * 0.02:
        raise RuntimeError(
            f"S({variant}) NAV 최저점이 시작자본의 {_min_nav / START_CAPITAL * 100:.2f}%까지 붕괴 — "
            "개별 비중 캡 15% long-only에서 −98%는 시장 손실이 아니라 회계 버그 신호입니다."
        )

    return _compute_result(nav_series, trades, START_CAPITAL, label, open_positions=positions)


# ──────────────────────────────────────────────────────────────────────────────
# Strategy T: 코어-KOSPI 샹들리에 (KOSPI-parked idle cash)
#
# 설계 원칙:
#   - D+ Chandelier Optuna 규칙(진입/청산/사이징)과 완전 동일.
#   - 유휴 현금(비어있는 슬롯 현금 + DCA 기여금) → 모두 KOSPI 지수 익스포저로 주차.
#   - NAV = 주식 포지션 + KOSPI 파킹 잔액.
#   - 일별: 파킹 잔액은 KOSPI close-to-close 수익률을 반영.
#   - 진입 시: 필요 금액만큼 KOSPI 익스포저 매도 (비용 0.05%/side 인덱스 ETF 가정)
#             → 해당 금액으로 주식 매수 (비용 0.3%/side 기존과 동일).
#   - 청산 시: 주식 매도 수익금(비용 0.3% 후) → KOSPI 익스포저 매수 (비용 0.05%).
#   - 이 설계에서 전략의 베이스라인 = KOSPI DCA.
#     주식 픽은 KOSPI 대비 순 알파를 더하거나 뺄 뿐.
#   - DCA 기여금: KOSPI 익스포저로 즉시 편입 (이 시뮬레이션은 NAV-only, DCA 없음,
#     같은 START_CAPITAL 100M 사용 — DCA 비교는 wealth_sim에서 처리).
#   - KOSPI 인덱스 ETF 편도 비용 0.05% 가정: 실제 KODEX200 기준 0.02~0.05% 스프레드.
#     이 가정을 method note에 명시.
#
# T  (always-KOSPI): 항상 KOSPI 파킹.
# T- (regime-aware): KOSPI < 200MA이면 파킹 이자율 0% (현금). Faber 레짐.
#
# CSV: 주식 거래만 기록 + 헤더 주석에 "KOSPI 파킹 거래 미포함" 명시.
# ──────────────────────────────────────────────────────────────────────────────


def run_parking_core_chandelier(
    prices: dict[str, pd.DataFrame],
    reports: list[tuple[dt.date, str, str, int]],
    calendar: list[dt.date],
    label: str,
    parking: pd.Series,
    atr_period: int,
    atr_mult: float,
    max_positions: int,
    ticker_reports: dict[str, list[dict]] | None = None,
    record_full_trades: bool = False,
    regime_aware: bool = False,
    regime_index: pd.Series | None = None,
    parking_name: str = "KOSPI",
    *, entry_schedule: dict | None = None, initial_capital: float = 100_000_000.0,
    collect_history: bool = False,
) -> dict:
    """Shared daily engine for T/T-/W backtests and timestamped forward paper accounts."""
    from .parking_engine import simulate
    return simulate(prices, reports, calendar, label, parking, atr_period, atr_mult, max_positions,
                    ticker_reports, record_full_trades, regime_aware, regime_index, parking_name,
                    entry_schedule=entry_schedule, initial_capital=initial_capital,
                    collect_history=collect_history)


