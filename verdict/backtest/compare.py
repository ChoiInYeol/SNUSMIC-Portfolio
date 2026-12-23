"""What a strategy is held against: indices with dividends, the saving plans' indices, and the mix W keeps idle money in."""
from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd

from verdict import lake
from verdict.backtest import fx
from verdict.prices.indices import (
    load_gld, load_kospi, load_kospi_total_return, load_nasdaq, load_nasdaq_total_return, load_sp500, load_sp500_total_return,
    load_usdkrw,
)


def align_causal_quotes(series: pd.Series, index: pd.DatetimeIndex, name: str) -> pd.Series:
    """Carry only earlier observations; reject prices not yet observable at the start."""
    aligned = series.reindex(series.index.union(index)).ffill().reindex(index)
    if aligned.empty or not np.isfinite(aligned.to_numpy(dtype=float)).all() or (aligned <= 0).any():
        raise ValueError(f"{name}: missing finite positive point-in-time quote")
    return aligned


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
    fx_src = usdkrw if usdkrw is not None else fx.usdkrw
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
    fx.set_usdkrw(series[4])
    return tuple(series)


def load_dca_benchmarks(index: pd.DatetimeIndex) -> dict[str, pd.Series]:
    """Monthly-contribution comparisons from prices/benchmarks.py, in KRW on the strategy calendar."""
    frame = pd.read_csv(lake.GOLD_BENCHMARKS, index_col=0, parse_dates=True)
    if fx.usdkrw is None:
        raise ValueError("USDKRW: no quotes to value the US benchmarks in KRW")
    usdkrw = align_causal_quotes(fx.usdkrw, index, "USDKRW")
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
