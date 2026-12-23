"""Return, fall and Sharpe ratio of a daily value, by year and period, and what is left of a Sharpe after many tries."""
from __future__ import annotations

import math
from statistics import NormalDist

import numpy as np
import pandas as pd

from verdict.backtest.config import CASH_YIELD_DAILY, IS_END, OOS_START


def excess_sharpe_daily(nav: pd.Series) -> float | None:
    """Per-step Sharpe of NAV returns in excess of the idle-cash rate.

    Every engine credits CASH_YIELD_DAILY to idle cash on each step, so that rate is the
    risk-free return here: a book that only sits in cash scores None, not a large number.
    """
    excess = nav.pct_change().dropna() - CASH_YIELD_DAILY
    sd = float(excess.std()) if len(excess) > 1 else float("nan")
    if not math.isfinite(sd) or sd < 1e-12:
        return None
    return float(excess.mean()) / sd


def excess_sharpe(nav: pd.Series) -> float | None:
    daily = excess_sharpe_daily(nav)
    return None if daily is None else daily * math.sqrt(252)


# ──────────────────────────────────────────────────────────────────────────────
# Shared result computation
# ──────────────────────────────────────────────────────────────────────────────

def compute_result(
    nav_series: list[tuple[str, float]],
    trades: list[dict],
    start_capital: float,
    label: str,
    open_positions: dict | None = None,
) -> dict:
    nav_df = pd.Series({pd.Timestamp(d): v for d, v in nav_series}).sort_index()
    _tr_raw = nav_df.iloc[-1] / start_capital - 1
    total_return = float(_tr_raw) if not math.isnan(_tr_raw) else 0.0
    years = (nav_df.index[-1] - nav_df.index[0]).days / 365.25
    _cagr_raw = (nav_df.iloc[-1] / start_capital) ** (1 / years) - 1 if years > 0 else None
    cagr = _cagr_raw if (_cagr_raw is not None and not math.isnan(_cagr_raw) and not math.isinf(_cagr_raw)) else None
    sharpe = excess_sharpe(nav_df)
    # Drawdown starts at the supplied capital, before any first-day fees/trades.
    _mdd_path = pd.concat([
        pd.Series([float(start_capital)], index=[nav_df.index[0] - pd.Timedelta(nanoseconds=1)]),
        nav_df,
    ])
    _mdd_raw = float((_mdd_path / _mdd_path.cummax() - 1).min())
    mdd = _mdd_raw if not math.isnan(_mdd_raw) else 0.0

    closed_trades = [t for t in trades if not t.get("exit_reason", "").endswith("미청산")]
    wins = [t for t in closed_trades if t["return_pct"] > 0]
    # Fills exist only when every lot is one buy and one sell (see accounting.close_trade); otherwise the book has holdings only.
    lots = [(t.pop("_fills", None), not t.get("exit_reason", "").endswith("미청산")) for t in trades]
    fills = [f for pair, closed in lots if pair for f in (pair if closed else pair[:1])]
    fills.sort(key=lambda f: (f["date"], f["side"] == "buy"))  # same-day exits precede entries

    is_mask = nav_df.index.date <= IS_END
    oos_mask = nav_df.index.date >= OOS_START

    def period_metrics(mask: pd.Series) -> dict:
        sub = nav_df[mask]
        if len(sub) < 2:
            return {}
        period_start = float(start_capital) if sub.index[0] == nav_df.index[0] else float(sub.iloc[0])
        _total = sub.iloc[-1] / period_start - 1
        _years = (sub.index[-1] - sub.index[0]).days / 365.25
        _cagr_raw = (sub.iloc[-1] / period_start) ** (1 / _years) - 1 if _years > 0 else None
        _cagr = _cagr_raw if (_cagr_raw is not None and not math.isnan(_cagr_raw) and not math.isinf(_cagr_raw)) else None
        _sharpe = excess_sharpe(sub)
        _period_path = pd.concat([
            pd.Series([period_start], index=[sub.index[0] - pd.Timedelta(nanoseconds=1)]),
            sub,
        ])
        _mdd_raw = float((_period_path / _period_path.cummax() - 1).min())
        _mdd = _mdd_raw if not math.isnan(_mdd_raw) else 0.0
        return {
            "start": sub.index[0].date().isoformat(),
            "end": sub.index[-1].date().isoformat(),
            "total_return_pct": round(float(_total) * 100, 2) if not math.isnan(_total) else None,
            "cagr_pct": round(_cagr * 100, 2) if _cagr is not None else None,
            "sharpe": round(_sharpe, 2) if _sharpe is not None else None,
            "mdd_pct": round(_mdd * 100, 2),
        }

    result: dict = {
        "label": label,
        "metrics": {
            "start": nav_series[0][0],
            "end": nav_series[-1][0],
            "initial_capital_krw": round(float(start_capital), 2),
            "final_nav_krw": round(float(nav_df.iloc[-1]), 2),
            "pnl_krw": round(float(nav_df.iloc[-1] - start_capital), 2),
            "total_return_pct": round(total_return * 100, 2),
            "cagr_pct": round(cagr * 100, 2) if cagr is not None else None,
            "sharpe": round(sharpe, 2) if sharpe is not None else None,
            "mdd_pct": round(mdd * 100, 2),
            "trades": len(closed_trades),
            "win_rate_pct": round(len(wins) / len(closed_trades) * 100, 1) if closed_trades else None,
            "avg_hold_days": round(sum(t["days"] for t in closed_trades) / len(closed_trades), 1) if closed_trades else None,
        },
        "in_sample": period_metrics(is_mask),
        "out_of_sample": period_metrics(oos_mask),
        **({"execution": {"fills": fills}} if all(pair for pair, _ in lots) else {}),
        "trades": trades,
        "nav_df": nav_df,
    }
    if open_positions is not None:
        result["open_positions"] = open_positions
    return result


def compute_dsr_stats(all_strategies: dict[str, dict], retired: dict[str, float] | None = None) -> dict[str, dict]:
    """Deflated Sharpe Ratio (Bailey & López de Prado 2014) — 다중검정 보정.

    N개 변형을 같은 데이터에서 시도해 최고를 고르는 선택 과정 자체가 헤드라인
    샤프를 부풀린다. SR0 = N번의 무정보 시도에서 기대되는 최대 샤프(시도 간
    샤프 분산 기반, E[max] of N gaussians). DSR = P(진짜 SR > SR0) — 비정규성
    (왜도·첨도) 보정 포함. PSR = P(진짜 SR > 0), 단일 전략 기준.

    DSR ≥ 0.95: N개를 시도해 골랐다는 사실을 감안해도 스킬이 유의.
    retired: 더 계산하지 않는 변형의 은퇴 시점 일간 샤프. 시도 수와 시도 간 분산에 포함된다.
    """
    norm = NormalDist()  # stdlib: scipy.stats took 0.5s to import for two functions

    sr_daily: dict[str, float] = {}
    moments: dict[str, tuple[int, float, float]] = {}
    for key, r in all_strategies.items():
        nav = r.get("nav_df")
        if nav is None or len(nav) < 30:
            continue
        ret = nav.pct_change().dropna()
        daily = excess_sharpe_daily(nav)
        if daily is None:
            continue
        sr_daily[key] = daily
        # pandas kurt()는 excess → γ4 = kurt + 3
        moments[key] = (len(ret), float(ret.skew()), float(ret.kurt()) + 3.0)

    trials = list(sr_daily.values()) + list((retired or {}).values())
    n_trials = len(trials)
    if n_trials < 2:
        return {}

    var_sr = float(np.var(trials, ddof=1))
    emc = 0.5772156649015329  # Euler–Mascheroni
    sr0 = (
        math.sqrt(var_sr)
        * ((1 - emc) * norm.inv_cdf(1 - 1 / n_trials) + emc * norm.inv_cdf(1 - 1 / (n_trials * math.e)))
        if var_sr > 0
        else 0.0
    )

    out: dict[str, dict] = {}
    for key, sr in sr_daily.items():
        t, skew, kurt = moments[key]
        denom = 1 - skew * sr + (kurt - 1) / 4 * sr * sr
        if denom <= 0 or t < 2:
            continue
        scale = math.sqrt(t - 1) / math.sqrt(denom)
        out[key] = {
            "psr": round(float(norm.cdf(sr * scale)), 4),
            "dsr": round(float(norm.cdf((sr - sr0) * scale)), 4),
            "sr0_annualized": round(sr0 * math.sqrt(252), 3),
            "n_trials": n_trials,
            "significant_after_deflation": bool(norm.cdf((sr - sr0) * scale) >= 0.95),
        }
    return out
