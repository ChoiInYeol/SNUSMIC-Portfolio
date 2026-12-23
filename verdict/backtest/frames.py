"""Stored prices as the engines read them: with indicator columns, and looked up by day without pandas' overhead."""
from __future__ import annotations

import datetime as dt
import math
import pickle
from pathlib import Path

import numpy as np
import pandas as pd

from verdict import lake
from verdict.backtest.config import ATR_PERIOD

# ── Price warehouse cache (perf only — results identical) ─────────────────────
# Parsed CSV + indicator columns are pickled to data/gold/_cache/price_frames/, keyed by the
# source file's (mtime_ns, size) plus a code version tag. Pickle round-trips
# float64 bit-exactly, so cached frames are identical to freshly computed ones.
_PRICE_CACHE_DIR = lake.GOLD_CACHE / "price_frames"
# Bump when load_prices indicator logic changes (invalidates all cached frames)
_PRICE_CACHE_VERSION = "v4"


def _load_prices_uncached(path: Path) -> pd.DataFrame | None:
    try:
        df = pd.read_csv(path, index_col=0, parse_dates=True).sort_index()
    except Exception:
        return None
    if df.empty or "close" not in df:
        return None
    # KR CSVs may use Korean 날짜 header — already handled by index_col=0
    df = df[~df.index.duplicated(keep="last")]

    # Ensure required columns exist
    for col in ["open", "high", "low", "close"]:
        if col not in df.columns:
            return None

    # Averaged over the sessions a share traded on. A halted one is stored with 0 for its open, high and low: read as a range
    # from the last close to 0, it put the stop of a share bought in the two months after below nothing.
    prev_close = df["close"].shift(1)
    tr = pd.concat(
        [df["high"] - df["low"], (df["high"] - prev_close).abs(), (df["low"] - prev_close).abs()],
        axis=1,
    ).max(axis=1)[df["low"] != 0]

    def average(sessions: int, least: int) -> pd.Series:
        return tr.rolling(sessions, min_periods=least).mean().reindex(df.index).ffill()

    df["atr"] = average(ATR_PERIOD, ATR_PERIOD // 2)
    # ATR(20)/ATR(63) for W's chandelier search space and the paper accounts
    df["atr20"], df["atr63"] = average(20, 10), average(63, 63)
    # ATR(14) and the 50-day average for the extension gauge on open positions
    df["atr14"] = average(14, 7)
    df["ma50"] = df["close"].rolling(50, min_periods=25).mean()
    df["ma200"] = df["close"].rolling(200, min_periods=100).mean()
    return df


def load_prices(ticker: str, market: str = "KR") -> pd.DataFrame | None:
    """주가 데이터 로드. market='KR' → KR_{ticker}.csv, market='US' → US_{ticker}.csv"""
    if market == "US":
        path = lake.SILVER_PRICES / f"US_{ticker}.csv"
    else:
        path = lake.SILVER_PRICES / f"KR_{ticker}.csv"

    if not path.exists():
        return None

    st = path.stat()
    cache_key = (_PRICE_CACHE_VERSION, pd.__version__, st.st_mtime_ns, st.st_size)
    cache_file = _PRICE_CACHE_DIR / f"{path.stem}.pkl"
    if cache_file.exists():
        try:
            with open(cache_file, "rb") as fh:
                stored_key, df = pickle.load(fh)
            if stored_key == cache_key:
                return df
        except Exception:
            pass  # corrupt/stale cache — recompute below

    df = _load_prices_uncached(path)
    if df is None:
        return None
    try:
        _PRICE_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        tmp = cache_file.with_suffix(".tmp")
        with open(tmp, "wb") as fh:
            pickle.dump((cache_key, df), fh, protocol=pickle.HIGHEST_PROTOCOL)
        tmp.replace(cache_file)
    except Exception:
        pass  # cache write failure is non-fatal
    return df


# ── Fast point lookups (perf only — results identical) ────────────────────────
# pd.Series.asof / df.loc[ts] dominate the per-day simulation loops. These
# helpers do the same lookups via numpy searchsorted / a per-frame position map,
# returning the exact same float64 values.

def asof_raw(series: pd.Series, ts: pd.Timestamp) -> float:
    """Exact mirror of float(series.asof(ts)) for a sorted DatetimeIndex.

    Series.asof returns the last non-NaN value at or before ts (NaN if none).
    """
    idx = series.index.values.view("i8")
    pos = int(idx.searchsorted(ts.value, side="right")) - 1
    vals = series.to_numpy()
    if vals.dtype.kind == "f":
        while pos >= 0 and np.isnan(vals[pos]):
            pos -= 1
    return float(vals[pos]) if pos >= 0 else float("nan")


def asof_value(series: pd.Series, day: dt.date) -> float:
    value = asof_raw(series, pd.Timestamp(day))
    return value if not math.isnan(value) else 0.0


class _FastFrame:
    """Per-DataFrame numpy views: {timestamp→row position} + column arrays."""
    __slots__ = ("df", "pos", "cols", "dates", "ns")

    def __init__(self, df: pd.DataFrame) -> None:
        self.df = df
        self.ns = df.index.values.view("i8")
        self.pos = {int(v): i for i, v in enumerate(self.ns)}
        self.cols: dict[str, np.ndarray] = {}
        self.dates: list[dt.date] | None = None


_FAST_FRAMES: dict[int, _FastFrame] = {}


def _fast_frame(df: pd.DataFrame) -> _FastFrame:
    ff = _FAST_FRAMES.get(id(df))
    if ff is None or ff.df is not df:
        ff = _FastFrame(df)
        _FAST_FRAMES[id(df)] = ff
    return ff


def price_at(df: pd.DataFrame, day_ts: pd.Timestamp, col: str) -> float | None:
    """float(df.loc[day_ts][col]) if day_ts in df.index else None."""
    ff = _fast_frame(df)
    i = ff.pos.get(day_ts.value)
    if i is None:
        return None
    arr = ff.cols.get(col)
    if arr is None:
        arr = ff.cols[col] = df[col].to_numpy()
    return float(arr[i])


def asof_col(df: pd.DataFrame, col: str, day: dt.date) -> float:
    """asof_value(df[col], day) from the frame's cached arrays: the last non-NaN value on or before day, 0.0 if none."""
    ff = _fast_frame(df)
    arr = ff.cols.get(col)
    if arr is None:
        arr = ff.cols[col] = df[col].to_numpy()
    pos = int(ff.ns.searchsorted(pd.Timestamp(day).value, side="right")) - 1
    if arr.dtype.kind == "f":
        while pos >= 0 and np.isnan(arr[pos]):
            pos -= 1
    value = float(arr[pos]) if pos >= 0 else float("nan")
    return value if not math.isnan(value) else 0.0


def frame_dates(df: pd.DataFrame) -> list[dt.date]:
    """[ts.date() for ts in df.index], converted once per frame."""
    ff = _fast_frame(df)
    if ff.dates is None:
        ff.dates = list(df.index.date)
    return ff.dates


def has_day(df: pd.DataFrame, day_ts: pd.Timestamp) -> bool:
    """Equivalent to `day_ts in df.index` (unique sorted index)."""
    return day_ts.value in _fast_frame(df).pos
