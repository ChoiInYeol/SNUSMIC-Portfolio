"""Bring one share's or index's stored prices up to a day, asking only for what is missing.

Korea comes from prices/marcap.py, the rest from prices/yahoo.py. A series whose adjusted past no longer matches (a split, a
dividend) is fetched whole again. What a source answers goes to bronze before anything is written to silver (store.py).
"""
from __future__ import annotations

import datetime as dt
import json
import math
import sys
import time
from collections.abc import Callable
from pathlib import Path

import pandas as pd

from verdict import lake
from verdict.files import replace_atomic
from verdict.prices import marcap, yahoo
from verdict.prices.clock import closed_bar_end
from verdict.prices.store import read_price_csv, record_raw_prices, write_silver_prices


def fetch_kr_prices(ticker: str, start: dt.date, end: dt.date) -> pd.DataFrame:
    end = closed_bar_end("KR", end)
    if start > end:
        return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])
    raw = marcap.quotes(ticker, start, end)
    record_raw_prices("marcap", f"KR_{ticker}", raw, library="marcap",
                      request={"ticker": ticker, "start": start.isoformat(), "end": end.isoformat(), "adjusted": False,
                               "source": f"FinanceData/marcap through {marcap.ARCHIVE_END}, then yfinance bars with "
                                         "FinanceData/fdr_krx_data_cache base prices"})
    return marcap.adjust(raw)


INDEX_SYMBOLS = {"US": "^GSPC", "KOSPI": "^KS11", "KOSDAQ": "^KQ11"}


def fetch_index(name: str, start: dt.date, end: dt.date) -> pd.DataFrame:
    df = fetch_us_prices(INDEX_SYMBOLS[name], start, end, symbol=f"IDX_{name}", market="US" if name == "US" else "KR")
    if name == "US":
        return df
    # Yahoo fills a missing Korean session with the previous close and zero volume; drop those days.
    return df.loc[df["volume"] > 0, ["close"]] if "volume" in df else df[["close"]]


def _history_requested(symbol: str, start: dt.date, cached: pd.DataFrame) -> bool:
    """Remember exhausted pre-IPO history requests instead of re-downloading them daily."""
    path = lake.GOLD_CACHE / "price_coverage" / f"{symbol}.json"
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        return (doc["schema_version"] == "1.0" and dt.date.fromisoformat(doc["requested_start"]) <= start
                and doc["first_quote"] == cached.index[0].date().isoformat())
    except (OSError, ValueError, KeyError, TypeError):
        return False


def _remember_history(symbol: str, start: dt.date, frame: pd.DataFrame) -> None:
    if len(frame) >= 20:  # a 1-row response is a vendor hiccup, not a listing date
        doc = {"schema_version": "1.0", "requested_start": start.isoformat(),
               "first_quote": frame.index[0].date().isoformat()}
        try:
            replace_atomic(lake.GOLD_CACHE / "price_coverage" / f"{symbol}.json",
                           lambda fh: json.dump(doc, fh))
        except OSError as exc:
            print(f"WARNING: could not cache price request coverage for {symbol}: {type(exc).__name__}", file=sys.stderr)


def topped_up(key: str, stored: pd.DataFrame, start: dt.date, ask: Callable[[dt.date], pd.DataFrame]) -> pd.DataFrame:
    """`stored` with the sessions `ask(since)` adds to it, written to silver as `key` when there are any.

    Days already held are asked for again. The oldest of them tells whether the past was restated: a new-basis tail behind
    an old-basis history fakes a jump. The later ones let an official bar replace one built from hours (yahoo.py).
    """
    korean = key.startswith("KR_")  # held quotes, in whole won: nothing to replace, and rounding is no restatement
    again, tolerance = (dt.timedelta(0), 0.001) if korean else (yahoo.OVERLAP, 0.0002)
    fresh = ask(max(stored.index[0], stored.index[-1] - again).date())
    if fresh.empty or fresh.index[-1] <= stored.index[-1]:
        return stored
    seen = fresh.index.intersection(stored.index)
    if len(seen) and abs(float(fresh["close"][seen[0]]) / float(stored["close"][seen[0]]) - 1) > tolerance:
        whole = ask(min(start, stored.index[0].date()))
        # Empty: keep what is there and ask again tomorrow; splicing would store the jump for good.
        return stored if whole.empty else write_silver_prices(key, whole.reindex(columns=stored.columns), out_dir=lake.SILVER_PRICES)
    return write_silver_prices(key, pd.concat([stored, fresh.reindex(columns=stored.columns)]), out_dir=lake.SILVER_PRICES)


def fetch_index_cached(name: str, start: dt.date, as_of: dt.date, *, cache_only: bool = False) -> pd.DataFrame:
    as_of = closed_bar_end("US" if name == "US" else "KR", as_of)
    cache_path = lake.SILVER_PRICES / f"IDX_{name}.csv"
    cached: pd.DataFrame | None = None
    if cache_path.exists():
        try:
            cached = read_price_csv(cache_path)
            cached = cached.loc[cached.index <= pd.Timestamp(as_of)]
        except Exception:  # noqa: BLE001
            cached = None
    if cache_only:
        return cached if cached is not None else pd.DataFrame()
    if cached is not None and not cached.empty and (cached.index[0].date() <= start + dt.timedelta(days=12)
                                                    or _history_requested(f"IDX_{name}", start, cached)):
        if cached.index[-1].date() >= as_of:
            return cached
        return topped_up(f"IDX_{name}", cached, start, lambda since: fetch_index(name, since, as_of))
    df = fetch_index(name, start, as_of)
    if not df.empty:
        df = write_silver_prices(f"IDX_{name}", df, out_dir=lake.SILVER_PRICES)
        _remember_history(f"IDX_{name}", start, df)
    return df


KR_RECHECK_DAYS = 400


def kr_history_differs(ticker: str, cached: pd.DataFrame, as_of: dt.date) -> bool:
    """Whether the cached rows disagree with what marcap.adjust makes of the held quotes today.

    Those rows are already in memory, so this costs no request. The prices of the last ~year catch a corporate
    action since the last bar, an official bar that took the place of one built from hours, and closes stored before
    the switch to the archive: pykrx served something other than the regular-session close from 2026-09-14 (AUDIT D-17).
    Over the whole history price times volume must be the value traded: until 2026-12-23 volumes before a split were
    stored unadjusted beside adjusted prices.
    """
    since = max(cached.index[0].date(), as_of - dt.timedelta(days=KR_RECHECK_DAYS))
    fresh = marcap.adjust(marcap.quotes(ticker, since, closed_bar_end("KR", as_of)))[["open", "high", "low", "close"]]
    if cached.index[-1] > (pd.Timestamp(marcap.ARCHIVE_END) if fresh.empty else fresh.index[-1]):
        return False  # sessions after the archive were not served this run; replacing the cache would lose them
    old = cached[fresh.columns].apply(pd.to_numeric, errors="coerce")
    common = fresh.index.intersection(old.index)
    if (fresh.loc[common] - old.loc[common]).abs().gt(0.001 * old.loc[common, "close"], axis=0).any(axis=None):
        return True
    held = marcap.held(ticker)
    traded = (cached["close"] * cached["volume"] / (held["Close"] * held["Volume"])).dropna()
    return bool(((traded - 1).abs() > 0.01).any())


def fetch_prices(market: str, ticker: str, start: dt.date, end: dt.date) -> pd.DataFrame:
    if market == "KR":
        return fetch_kr_prices(ticker, start, end)
    return fetch_us_prices(ticker, start, end)


def fetch_prices_cached(market: str, ticker: str, start: dt.date, as_of: dt.date, sleep: float,
                        *, cache_only: bool = False) -> pd.DataFrame:
    """일별 시세를 silver 시세(data/silver/prices/)에 캐시하고 누락 구간만 증분 조회한다."""
    as_of = closed_bar_end(market, as_of)
    # Korean quotes (marcap.load_recent) and US windows were batch-downloaded beforehand;
    # only the odd single download (a restated history) is left, so no pause between calls.
    if market == "KR" or (market == "US" and _US_PREFETCH):
        sleep = 0.0
    cache_path = lake.SILVER_PRICES / f"{market}_{ticker}.csv"
    cached: pd.DataFrame | None = None
    if cache_path.exists():
        try:
            cached = read_price_csv(cache_path)
            cached = cached.loc[cached.index <= pd.Timestamp(as_of)]
        except Exception as exc:  # noqa: BLE001 - 손상 캐시는 새로 받는다
            if cache_only:
                raise ValueError(f"invalid cached prices: {market}/{ticker}") from exc
            cached = None

    if cache_only:
        if cached is None:
            return pd.DataFrame()  # known unavailable/delisted quotes remain explicitly unpriced
        if not cached.empty:
            close = pd.to_numeric(cached["close"], errors="raise")
            if not cached.index.is_monotonic_increasing or cached.index.has_duplicates or \
                    close.isna().any() or not close.map(math.isfinite).all() or (close <= 0).any():
                raise ValueError(f"invalid cached prices: {market}/{ticker}")
        return cached

    if cached is not None and not cached.empty and (cached.index[0].date() <= start + dt.timedelta(days=12)
                                                    or _history_requested(f"{market}_{ticker}", start, cached)):
        if market == "KR" and kr_history_differs(ticker, cached, as_of):
            full = fetch_prices(market, ticker, min(start, cached.index[0].date()), as_of)
            if not full.empty:
                return write_silver_prices(f"{market}_{ticker}", full, out_dir=lake.SILVER_PRICES)
        if cached.index[-1].date() >= as_of:
            return cached
        time.sleep(sleep)
        return topped_up(f"{market}_{ticker}", cached, start, lambda since: fetch_prices(market, ticker, since, as_of))

    df = fetch_prices(market, ticker, start, as_of)
    time.sleep(sleep)
    if not df.empty:
        df = write_silver_prices(f"{market}_{ticker}", df, out_dir=lake.SILVER_PRICES)
        _remember_history(f"{market}_{ticker}", start, df)
    return df


# US windows downloaded together before the per-ticker loop: {(ticker, start, end): rows}.
_US_PREFETCH: dict[tuple[str, dt.date, dt.date], pd.DataFrame] = {}


def _cached_span(path: Path, as_of: dt.date) -> tuple[dt.date, dt.date] | None:
    """First and last cached dates on or before as_of, read from the file's ends."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
        dates = [dt.date.fromisoformat(line.split(",", 1)[0][:10]) for line in lines[1:] if line]
    except (OSError, ValueError):
        return None
    dates = [d for d in dates if d <= as_of]
    return (dates[0], dates[-1]) if dates else None


def prefetch_us_prices(starts: dict[str, dt.date], as_of: dt.date) -> None:
    """Download every US ticker's missing window in one batched call per window.

    fetch_prices_cached asks for the same windows one ticker at a time; it now finds them here. The batch
    returns the same rows and values as single downloads (yfinance runs the same per-ticker request), and
    anything not prefetched (a restated history, a failed batch) still downloads on its own.
    """
    end = closed_bar_end("US", as_of)
    windows: dict[dt.date, dict[str, dt.date | None]] = {}  # first day to ask for: each ticker's last day held
    for ticker, start in starts.items():
        span = _cached_span(lake.SILVER_PRICES / f"US_{ticker}.csv", end)
        if span and (span[0] <= start + dt.timedelta(days=12)
                     or _history_requested(f"US_{ticker}", start, pd.DataFrame(index=pd.to_datetime([span[0]])))):
            if span[1] >= end:
                continue
            windows.setdefault(max(span[0], span[1] - yahoo.OVERLAP), {})[ticker] = span[1]
        else:
            windows.setdefault(start, {})[ticker] = None
    for start, tickers in windows.items():
        try:
            bars = yahoo.daily(list(tickers), start, end, held={ticker: day for ticker, day in tickers.items() if day},
                               names={ticker: f"US_{ticker}" for ticker in tickers})
        except Exception as exc:  # noqa: BLE001 - each ticker falls back to its own download
            print(f"US batch download failed ({len(tickers)} tickers from {start}): {exc}", file=sys.stderr)
            continue
        _US_PREFETCH.update({(ticker, start, end): rows for ticker in tickers if len(rows := yahoo.rows(bars, ticker))})
    print(f"US prices: {len(_US_PREFETCH)} windows prefetched in {len(windows)} batches", flush=True)


def fetch_us_prices(ticker: str, start: dt.date, end: dt.date, symbol: str | None = None,
                    market: str = "US") -> pd.DataFrame:
    end = closed_bar_end(market, end)
    if symbol is None and (rows := _US_PREFETCH.pop((ticker, start, end), None)) is not None:
        return rows
    if start > end:
        return yahoo.rows(pd.DataFrame(), ticker)
    return yahoo.rows(yahoo.daily([ticker], start, end, names={ticker: symbol or f"US_{ticker}"}), ticker)
