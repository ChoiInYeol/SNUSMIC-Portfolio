# -*- coding: utf-8 -*-
from __future__ import annotations

import datetime as dt
import math
import pickle
from pathlib import Path

import numpy as np
import pandas as pd

from .config import GOLD_CACHE, PRICE_DIR, ATR_PERIOD  # config puts scripts/ on sys.path
from lake_prices import record_raw_prices, write_silver_prices  # noqa: E402
from market_clock import closed_bar_end  # noqa: E402



# ──────────────────────────────────────────────────────────────────────────────
# Data loading helpers
# ──────────────────────────────────────────────────────────────────────────────

def _index_close(frame: pd.DataFrame, name: str, end: dt.date) -> pd.Series:
    if frame.empty or (end - frame.index[-1].date()).days > 10:
        raise RuntimeError(f"benchmark {name} is stale after refresh (requested through {end})")
    return frame["close"].sort_index()


def _fetch_index_yf(ticker: str, cache_name: str) -> pd.Series:
    """yfinance로 지수 종가 다운로드, silver 시세(PRICE_DIR)에 캐시. 원본 응답은 bronze에 기록."""
    cache_path = PRICE_DIR / f"IDX_{cache_name}.csv"
    import yfinance as yf  # type: ignore

    end = closed_bar_end("KR" if ticker == "^KS11" or ticker.endswith(".KS") else "FX" if cache_name == "USDKRW" else "US")
    exclusive_end = (end + dt.timedelta(days=1)).isoformat()
    if cache_path.exists():
        df = pd.read_csv(cache_path, index_col=0, parse_dates=True)
        df = df.loc[df.index <= pd.Timestamp(end)]
        if not df.empty:
            last_date = df.index[-1].date()
            if last_date >= end:
                return _index_close(df, cache_name, end)
            start_upd = last_date + dt.timedelta(days=1)
            raw = yf.download(ticker, start=start_upd.isoformat(), end=exclusive_end, progress=False, auto_adjust=True, threads=False)
            record_raw_prices("yfinance", f"IDX_{cache_name}", raw, library="yfinance",
                              request={"ticker": ticker, "start": start_upd.isoformat(), "end": end.isoformat(), "adjusted": True})
            if not raw.empty:
                raw.index = pd.to_datetime(raw.index)
                if isinstance(raw.columns, pd.MultiIndex):
                    raw.columns = [c[0].lower() for c in raw.columns]
                else:
                    raw.columns = [c.lower() for c in raw.columns]
                if "close" in raw.columns:
                    combined = write_silver_prices(f"IDX_{cache_name}", pd.concat([df, raw[["close"]]]), out_dir=PRICE_DIR)
                    return _index_close(combined, cache_name, end)
            return _index_close(df, cache_name, end)

    raw = yf.download(ticker, start="2007-01-01", end=exclusive_end, progress=False, auto_adjust=True, threads=False)
    record_raw_prices("yfinance", f"IDX_{cache_name}", raw, library="yfinance",
                      request={"ticker": ticker, "start": "2007-01-01", "end": end.isoformat(), "adjusted": True})
    if raw.empty:
        raise RuntimeError(f"yfinance returned empty data for {ticker}")
    raw.index = pd.to_datetime(raw.index)
    if isinstance(raw.columns, pd.MultiIndex):
        raw.columns = [c[0].lower() for c in raw.columns]
    else:
        raw.columns = [c.lower() for c in raw.columns]
    out = write_silver_prices(f"IDX_{cache_name}", raw[["close"]], out_dir=PRICE_DIR)
    return _index_close(out, cache_name, end)


def _fetch_us_stock_yf(ticker: str) -> bool:
    """US 주식 가격 yfinance로 다운로드 → silver US_{ticker}.csv 저장 (원본 응답은 bronze)."""
    import yfinance as yf  # type: ignore
    print(f"  Fetching US/{ticker} via yfinance...", flush=True)
    try:
        end = closed_bar_end("US")
        raw = yf.download(ticker, start="2007-01-01", end=(end + dt.timedelta(days=1)).isoformat(), progress=False, auto_adjust=True, threads=False)
        record_raw_prices("yfinance", f"US_{ticker}", raw, library="yfinance",
                          request={"ticker": ticker, "start": "2007-01-01", "end": end.isoformat(), "adjusted": True})
        if raw.empty:
            print(f"    WARNING: empty data for {ticker}", flush=True)
            return False
        raw.index = pd.to_datetime(raw.index)
        if isinstance(raw.columns, pd.MultiIndex):
            raw.columns = [c[0].lower() for c in raw.columns]
        else:
            raw.columns = [c.lower() for c in raw.columns]
        needed = [c for c in ["open", "high", "low", "close", "volume"] if c in raw.columns]
        out = write_silver_prices(f"US_{ticker}", raw[needed], out_dir=PRICE_DIR)
        print(f"    Saved US_{ticker}.csv ({len(out)} rows)", flush=True)
        return True
    except Exception as e:
        print(f"    ERROR fetching {ticker}: {e}", flush=True)
        return False


def load_kospi() -> pd.Series:
    # CI 콜드스타트(빈 캐시)에서도 동작하도록 파일이 없으면 yfinance로 받아 캐시한다
    return _fetch_index_yf("^KS11", "KOSPI")


def load_sp500() -> pd.Series:
    return _fetch_index_yf("^GSPC", "US")


def load_nasdaq() -> pd.Series:
    return _fetch_index_yf("^IXIC", "NASDAQ")


def load_gld() -> pd.Series:
    return _fetch_index_yf("GLD", "GLD")


# Total-return benchmarks. Strategies hold adjusted prices, so buy-and-hold comparisons use
# series that reinvest dividends. Regime filters and parking keep the price indices above.
KOSPI_TR_ETF = "359210.KS"  # KODEX 코스피TR: tracks the KOSPI total-return index, listed 2020-07-21
KOSPI_TR_LISTED_BY = dt.date(2020, 8, 1)


def load_kospi_total_return() -> pd.Series:
    """KOSPI with dividends reinvested: the TR ETF, extended back with the price index before its listing."""
    etf = _fetch_index_yf(KOSPI_TR_ETF, "KOSPI_TR")
    if etf.index[0].date() > KOSPI_TR_LISTED_BY:
        raise RuntimeError(f"KOSPI TR history is truncated: starts {etf.index[0].date()}")
    price = load_kospi()
    before = price.loc[price.index < etf.index[0]]
    if before.empty:
        return etf
    anchor = float(price.loc[:etf.index[0]].iloc[-1])
    return pd.concat([before * (float(etf.iloc[0]) / anchor), etf]).sort_index()


def load_sp500_total_return() -> pd.Series:
    return _fetch_index_yf("^SP500TR", "US_TR")


def load_nasdaq_total_return() -> pd.Series:
    return _fetch_index_yf("^XCMP", "NASDAQ_TR")


def load_usdkrw() -> pd.Series:
    """USDKRW 일별 환율 로드. KRW=X yfinance 심볼, silver IDX_USDKRW.csv 캐시."""
    return _fetch_index_yf("KRW=X", "USDKRW")


# ── Price warehouse cache (perf only — results identical) ─────────────────────
# Parsed CSV + indicator columns are pickled to data/gold/_cache/price_frames/, keyed by the
# source file's (mtime_ns, size) plus a code version tag. Pickle round-trips
# float64 bit-exactly, so cached frames are identical to freshly computed ones.
_PRICE_CACHE_DIR = GOLD_CACHE / "price_frames"
# Bump when load_prices indicator logic changes (invalidates all cached frames)
_PRICE_CACHE_VERSION = "v2"



def _load_prices_uncached(path: Path) -> pd.DataFrame | None:
    from .strategies import Q_BREAKOUT_DAYS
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

    prev_close = df["close"].shift(1)
    tr = pd.concat(
        [df["high"] - df["low"], (df["high"] - prev_close).abs(), (df["low"] - prev_close).abs()],
        axis=1,
    ).max(axis=1)
    df["atr"] = tr.rolling(ATR_PERIOD, min_periods=ATR_PERIOD // 2).mean()
    # ATR(20) for K R:R strategy
    df["atr20"] = tr.rolling(20, min_periods=10).mean()
    # ATR(63) for strategies that explicitly select the long lookback.
    df["atr63"] = tr.rolling(63, min_periods=63).mean()
    # ATR(14) for extension gauge (U 과열 스케일아웃)
    df["atr14"] = tr.rolling(14, min_periods=7).mean()
    ret = df["close"].pct_change()
    df["sharpe90"] = ret.rolling(90, min_periods=45).mean() / ret.rolling(90, min_periods=45).std() * math.sqrt(252)
    # Moving averages for various strategies
    df["ma50"]  = df["close"].rolling(50,  min_periods=25).mean()
    df["ma150"] = df["close"].rolling(150, min_periods=75).mean()
    df["ma200"] = df["close"].rolling(200, min_periods=100).mean()
    # 52-week high/low
    df["hi52w"] = df["high"].rolling(252, min_periods=126).max()
    df["lo52w"] = df["low"].rolling(252, min_periods=126).min()
    # Q 깡토: 60d-high breakout / 20d avg volume — precomputed once here instead of
    # rebuilding the full rolling series per ticker per day inside run_kangto_trend.
    # Same rolling ops on the same data → identical values.
    df["hi60"] = df["close"].rolling(Q_BREAKOUT_DAYS, min_periods=30).max()
    if "volume" in df.columns:
        df["vol20avg"] = df["volume"].rolling(20, min_periods=10).mean()
    # Supertrend(10, 3): standard Supertrend indicator
    #   basic upper/lower bands = hl2 ± multiplier * ATR(period)
    _atr10 = tr.rolling(10, min_periods=5).mean()
    _hl2 = (df["high"] + df["low"]) / 2
    _upper = _hl2 + 3.0 * _atr10
    _lower = _hl2 - 3.0 * _atr10
    # Supertrend state: True=bullish, False=bearish
    # Recurrence identical to the original .iloc loop, run on numpy arrays
    # (same float64 values, same min/max/comparison semantics — just faster).
    up = _upper.to_numpy()
    lo = _lower.to_numpy()
    cl_arr = df["close"].to_numpy()
    fu = up.copy()
    fl = lo.copy()
    trend = np.ones(len(df), dtype=bool)
    for i in range(1, len(df)):
        prev_fu = fu[i - 1]
        prev_fl = fl[i - 1]
        cu = up[i]
        cl = lo[i]
        pc = cl_arr[i - 1]
        # Adjust bands
        fu[i] = min(cu, prev_fu) if pc <= prev_fu else cu
        fl[i] = max(cl, prev_fl) if pc >= prev_fl else cl
        # Determine trend
        close_now = cl_arr[i]
        if trend[i - 1]:
            trend[i] = close_now >= fl[i]
        else:
            trend[i] = close_now > fu[i]
    df["supertrend_bull"] = pd.Series(trend, index=df.index)
    df["supertrend_upper"] = pd.Series(fu, index=df.index)
    df["supertrend_lower"] = pd.Series(fl, index=df.index)
    # RSI(2) for Connors mean-reversion (L strategy)
    delta = df["close"].diff()
    gain = delta.clip(lower=0)
    loss = (-delta).clip(lower=0)
    avg_gain = gain.ewm(com=1, adjust=False).mean()   # Wilder EMA with α=1/2
    avg_loss = loss.ewm(com=1, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, float("nan"))
    df["rsi2"] = 100 - 100 / (1 + rs)
    df["rsi2"] = df["rsi2"].fillna(50.0)
    return df


def load_prices(ticker: str, market: str = "KR") -> pd.DataFrame | None:
    """주가 데이터 로드. market='KR' → KR_{ticker}.csv, market='US' → US_{ticker}.csv"""
    if market == "US":
        path = PRICE_DIR / f"US_{ticker}.csv"
    else:
        path = PRICE_DIR / f"KR_{ticker}.csv"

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

def _fast_asof_raw(series: pd.Series, ts: pd.Timestamp) -> float:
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
    value = _fast_asof_raw(series, pd.Timestamp(day))
    return value if not math.isnan(value) else 0.0


class _FastFrame:
    """Per-DataFrame numpy views: {timestamp→row position} + column arrays."""
    __slots__ = ("df", "pos", "cols")

    def __init__(self, df: pd.DataFrame) -> None:
        self.df = df
        self.pos = {int(v): i for i, v in enumerate(df.index.values.view("i8"))}
        self.cols: dict[str, np.ndarray] = {}


_FAST_FRAMES: dict[int, _FastFrame] = {}


def _fast_frame(df: pd.DataFrame) -> _FastFrame:
    ff = _FAST_FRAMES.get(id(df))
    if ff is None or ff.df is not df:
        ff = _FastFrame(df)
        _FAST_FRAMES[id(df)] = ff
    return ff


def _px(df: pd.DataFrame, day_ts: pd.Timestamp, col: str) -> float | None:
    """float(df.loc[day_ts][col]) if day_ts in df.index else None."""
    ff = _fast_frame(df)
    i = ff.pos.get(day_ts.value)
    if i is None:
        return None
    arr = ff.cols.get(col)
    if arr is None:
        arr = ff.cols[col] = df[col].to_numpy()
    return float(arr[i])


def _has_day(df: pd.DataFrame, day_ts: pd.Timestamp) -> bool:
    """Equivalent to `day_ts in df.index` (unique sorted index)."""
    return day_ts.value in _fast_frame(df).pos
