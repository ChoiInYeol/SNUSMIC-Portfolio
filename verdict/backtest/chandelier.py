"""A trailing stop with idle cash left in cash, and the in-sample search with it that chose W's settings.

The choice is committed in chandelier_params.json, so every daily run uses the same rule. Search again with
`uv run python -m verdict.backtest.run --retune`.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import pandas as pd

from verdict.backtest import costs, fx
from verdict.backtest.accounting import build_pending_entries, close_trade, get_quote, liquidate_unquoted, try_enter
from verdict.backtest.config import CASH_YIELD_DAILY, START_CAPITAL
from verdict.backtest.frames import asof_col, has_day, price_at
from verdict.backtest.metrics import compute_result, excess_sharpe


def _atr_name(df: pd.DataFrame, period: int) -> str:
    """The precomputed ATR column for this period; missing periods are invalid."""
    column = {20: "atr20", 42: "atr", 63: "atr63"}.get(period)
    if column is None or column not in df.columns:
        raise ValueError(f"ATR({period}) is unavailable; refusing period fallback")
    return column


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
            q = get_quote(prices, ticker, day)
            if q is None or float(q["open"]) <= 0:
                continue
            exit_price = float(q["open"])
            cash += pos["shares"] * exit_price * fx.rate(pos.get("market", "KR"), day) * (1 - costs.current().sell)
            trades.append(close_trade(ticker, pos, day, exit_price, f"chandelier_ATR{atr_mult}",
                                      ticker_reports, record_full_trades, None))
            del positions[ticker]
            pending_exits.discard(ticker)

        if day in pending_entries:
            nav_now = cash + sum(p["shares"] * p["last_close"] * p.get("fx", 1.0) for p in positions.values())
            slots = max_positions - len(positions)
            candidates = list({t: (t, s, nc) for t, s, nc in pending_entries[day] if t not in positions}.values())
            for ticker, source, n_clubs in candidates[:slots]:
                pos, cash = try_enter(ticker, source, n_clubs, day, prices, positions, cash, nav_now, ticker_reports)
                if pos is not None:
                    df = prices[ticker]
                    atr_val = asof_col(df, _atr_name(df, atr_period), day - dt.timedelta(days=1))

                    stop = pos["entry_price"] - atr_mult * atr_val if atr_val else pos["entry_price"] * 0.75
                    pos["stop"] = stop
                    positions[ticker] = pos

        for ticker, pos in list(positions.items()):
            df = prices.get(ticker)
            if df is None or not has_day(df, day_ts):
                continue
            close = price_at(df, day_ts, "close")
            pos["last_close"] = close
            pos["fx"] = fx.rate(pos.get("market", "KR"), day)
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
        trades.append(close_trade(ticker, pos, last_day, pos["last_close"], "데이터_종료_미청산",
                                  ticker_reports, record_full_trades, None))

    return compute_result(nav_series, trades, START_CAPITAL, label, open_positions=positions)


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

# W's chandelier parameters are chosen once on in-sample data (which ends 2023-12-31) and committed here, so every
# daily run uses the same rule. `python -m verdict.backtest.run --retune` searches again and rewrites the file.
# A disk cache keyed on the data missed whenever an adjusted price moved, and the 120-trial search then
# ran again (75-105s) and could land on different parameters (max_positions 20 one run, 30 the next).
CHANDELIER_PARAMS_PATH = Path(__file__).with_name("chandelier_params.json")

FORCE_RETUNE = False  # set by --retune CLI flag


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
        prices, reports, is_calendar, "chandelier_IS",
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


def chandelier_params(
    prices: dict[str, pd.DataFrame],
    reports: list[tuple[dt.date, str, str, int]],
    calendar: list[dt.date],
    ticker_reports: dict[str, list[dict]] | None = None,
) -> dict:
    """W's stop and slot parameters: the committed in-sample choice (chandelier_params.json); --retune re-searches."""
    if FORCE_RETUNE or not CHANDELIER_PARAMS_PATH.exists():
        is_calendar = [d for d in calendar if IS_FOLD1_START <= d <= IS_FOLD2_END]
        tuned = _search_chandelier_params(prices, reports, is_calendar, ticker_reports)
        CHANDELIER_PARAMS_PATH.write_text(json.dumps(tuned, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"  Wrote {CHANDELIER_PARAMS_PATH.name}: {tuned['best_params']}", flush=True)
    tuned = json.loads(CHANDELIER_PARAMS_PATH.read_text(encoding="utf-8"))
    return {
        "best_params": tuned["best_params"],
        "best_objective": tuned["best_objective"],
        "fold1_sharpe": tuned["fold1_sharpe"],
        "fold2_sharpe": tuned["fold2_sharpe"],
        "tuned_on": tuned["tuned_on"],
        "n_trials": OPTUNA_N_TRIALS,
        "search_space": {
            "atr_period": [20, 42, 63],
            "atr_mult": {"min": 2.5, "max": 7.0, "step": 0.25},
            "max_positions": [10, 20, 30],
        },
        "methodology": (
            "IS 2-폴드 (2020-21, 2022-23), 목적함수 = min(fold1, fold2) − 0.1×|fold1−fold2|. "
            f"TPE sampler, seed={OPTUNA_SEED}, {OPTUNA_N_TRIALS} trials. W가 이 값을 그대로 쓴다. "
            "탐색공간 이산화: atr_mult step=0.25 (2-decimal grid). 파라미터 소수점 2자리 반올림."
        ),
    }
