"""The reports, prices and calendar a backtest runs on, from stored files only: nothing is fetched or tuned."""
from __future__ import annotations

import datetime as dt
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from verdict import lake
from verdict.backtest import compare, fx
from verdict.backtest.accounting import build_ticker_reports
from verdict.backtest.config import SIM_START, UNIVERSE_START
from verdict.backtest.frames import load_prices


def buy_reports(until: str | None = None) -> pd.DataFrame:
    """The buy reports the strategies act on, with `ticker_key`: the name prices and positions go by."""
    perf = pd.read_csv(lake.GOLD_REPORT_PERFORMANCE, encoding="utf-8-sig")
    perf = perf[perf.ticker.notna() & perf.report_date.notna() & (perf.rating_class == "buy") &
                (perf.report_date >= UNIVERSE_START.isoformat()) & (perf.report_date <= (until or "9999"))].copy()
    perf["ticker_key"] = perf.apply(lambda r: str(r.ticker).zfill(6) if r.market == "KR" else str(r.ticker), axis=1)
    return perf


def stored_prices(perf: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Prices of every reported share, from the price step (reports/build.py). One without a file is left out."""
    prices = {}
    for key, ticker, market in zip(perf.ticker_key, perf.ticker, perf.market):
        if key not in prices and (frame := load_prices(str(ticker), str(market))) is not None:
            prices[key] = frame
    return prices


def dated_reports(perf: pd.DataFrame, prices: dict[str, pd.DataFrame]) -> list[tuple[dt.date, str, str, int]]:
    """(day, share, source file, clubs that had covered the share by then) of every report on a share with prices, in order."""
    counts = point_in_time_school_counts(perf)
    days = [dt.date.fromisoformat(str(day)) for day in perf.report_date]
    return sorted((day, key, Path(str(source)).name, counts.get((key, day), 1))
                  for day, key, source in zip(days, perf.ticker_key, perf.source_file) if key in prices)


def load(as_of, reference=None):
    source = reference or lake.GOLD_BACKTEST
    model = json.loads(Path(source).read_text(encoding="utf-8"))
    perf = buy_reports(until=as_of)
    metadata = build_ticker_reports(perf)
    prices = {t: f.loc[:pd.Timestamp(as_of)].copy() for t, f in stored_prices(perf).items()}
    prices = {t: f for t, f in prices.items() if not f.empty}
    reports = dated_reports(perf, prices)
    # Every date any frame has a bar on, SIM_START..as_of (one array union instead of 900k Timestamp.date()).
    days = pd.DatetimeIndex(np.unique(np.concatenate([f.index.normalize().asi8 for f in prices.values()])))
    calendar = [d for d in days.date if SIM_START <= d <= dt.date.fromisoformat(as_of)]
    def index(name):
        path = lake.SILVER_PRICES / f"IDX_{name}.csv"
        frame = pd.read_csv(path, index_col=0, parse_dates=True).loc[:pd.Timestamp(as_of)]
        result = pd.to_numeric(frame["close"], errors="raise")
        if result.empty or result.isna().any() or (result <= 0).any():
            raise ValueError(f"invalid cached benchmark: {name}")
        return result
    rates = index("USDKRW")
    fx.set_usdkrw(rates)
    kospi, us, nasdaq, gold = (index(n) for n in ("KOSPI", "US", "NASDAQ", "GLD"))
    parking = compare.compute_all_weather(kospi, us, nasdaq, gold, calendar[0], calendar[-1], usdkrw=rates)
    selected = model.get("optuna_chandelier", {})
    params = selected["best_params"] if selected.get("adopted") else {"atr_period": 42, "atr_mult": 5.0, "max_positions": 20}
    h = hashlib.sha256(dataset_fingerprint(prices, reports, calendar).encode())
    for series in (kospi, us, nasdaq, gold, rates):
        h.update(series.to_csv(lineterminator="\n").encode())
    h.update(json.dumps(params, sort_keys=True).encode())
    return {"as_of": as_of, "prices": prices, "reports": reports, "calendar": calendar,
            "metadata": metadata, "parking": parking, "kospi": kospi, "fx": rates, "policy": params,
            "fingerprint": h.hexdigest(), "reference": model,
            "benchmarks": {"kospi": kospi, "sp500": us, "nasdaq": nasdaq, "gld": gold, "usdkrw": rates}}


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


def dataset_fingerprint(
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
    if fx.usdkrw is not None:
        rates = fx.usdkrw if through is None else fx.usdkrw.loc[:pd.Timestamp(through)]
        h.update(rates.index.values.tobytes())
        h.update(np.ascontiguousarray(rates.to_numpy()).tobytes())
    return h.hexdigest()
