"""The same monthly savings put into each strategy and index, and their daily lines for the chart."""
from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd

from verdict.backtest.config import DCA_BASE_MONTHLY, DCA_INITIAL, DCA_STEP, DCA_STEP_MONTHS, IS_END, START_CAPITAL


def in_sample_ratios(nav: pd.Series, kospi: pd.Series, all_weather: pd.Series) -> dict[str, float | None]:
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
