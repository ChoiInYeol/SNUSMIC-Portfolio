"""Benchmarks a reader could have bought every month, as daily total-return indices.

    uv run scripts/build_benchmarks.py

Writes gold/strategy/benchmarks.csv in local currency (the backtest converts US columns to KRW),
each column 1.0 on the first month-end:
  NASDAQ100  QQQ, dividend-adjusted
  SP500      SPY, dividend-adjusted
  KOSPI200   KODEX 200 (069500), dividend-adjusted
  US_TOP10   ten largest US companies, equal weight, rebalanced at every month-end close
  KR_TOP10   ten largest Korean common stocks (KOSPI + KOSDAQ), same rule

Top-10 membership uses only that month-end's data and is frozen in
bronze/benchmarks/top10/{region}/{YYYY-MM}.json (append-only). KR ranks KRX share counts x the
regular-session close. US ranks
shares outstanding x split-adjusted close over US_POOL: every company that has been a US top 10
since 2019. The pool is a superset, so the ranking itself uses no later data.
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
import lake  # noqa: E402
import marcap  # noqa: E402
from backtest.warehouse import _fetch_index_yf  # noqa: E402
from lake_prices import flush_bronze, record_raw_prices  # noqa: E402
from market_clock import closed_bar_end  # noqa: E402

FIRST_MONTH = "2019-12"  # month-end before the wealth simulation starts (SIM_START 2020-01-01)
TOP_N = 10
KEEP = 15                # members stored per snapshot, so the cut-off can be inspected
MIN_PRICED = 8           # a month with fewer priced members fails instead of shrinking the basket
STALE_DAYS = 10
MAX_MONTHS_BEHIND = 2  # a vendor outage may hold last members this long; beyond that the step fails
ETFS = {"NASDAQ100": ("QQQ", "QQQ"), "SP500": ("SPY", "SPY"), "KOSPI200": ("069500.KS", "KODEX200")}
COLUMNS = ["NASDAQ100", "SP500", "KOSPI200", "US_TOP10", "KR_TOP10"]
US_COLUMNS = ("NASDAQ100", "SP500", "US_TOP10")
US_POOL = ("AAPL", "MSFT", "AMZN", "GOOGL", "META", "NVDA", "TSLA", "BRK-B", "AVGO", "LLY", "JPM", "V", "UNH",
           "JNJ", "WMT", "XOM", "MA", "PG", "HD", "ORCL", "NFLX", "COST", "ABBV", "BAC", "PLTR")
SEC_HEADERS = {"User-Agent": "VerdictArchive research bot"}


# ── month-end snapshots ───────────────────────────────────────────────────────

def month_ends(calendar: pd.DatetimeIndex) -> dict[str, pd.Timestamp]:
    """Last session of every finished month from FIRST_MONTH. The current month is still open."""
    sessions = pd.Series(calendar, index=calendar)
    last = sessions.groupby(calendar.to_period("M")).max()
    current = str(calendar[-1].to_period("M"))
    return {str(p): ts for p, ts in last.items() if FIRST_MONTH <= str(p) < current}


def top(rows: list[dict]) -> list[dict]:
    return sorted(rows, key=lambda r: -r["mcap"])[:KEEP]


def load_snapshots(region: str) -> dict[str, dict]:
    folder = lake.BRONZE_BENCHMARK_TOP10 / region
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.json"))}


def write_snapshot(region: str, month: str, date: pd.Timestamp, members: list[dict], source: str) -> None:
    path = lake.BRONZE_BENCHMARK_TOP10 / region / f"{month}.json"
    if path.exists():
        return  # append-only: a month-end is decided once
    if len(members) < TOP_N:
        raise RuntimeError(f"{region} {month}: only {len(members)} ranked members")
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = {"region": region, "month": month, "date": date.date().isoformat(), "source": source, "members": members}
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def kr_members(date: pd.Timestamp) -> list[dict]:
    """KRX market caps of common shares (codes ending in 0; preferred shares end in 5, 7, 9 or K).

    The listing's own closes can be intraday, so they only shortlist; Yahoo's close ranks."""
    import yfinance as yf
    listing = marcap.latest_listing(date.date())
    if listing is None:
        raise RuntimeError(f"no KRX listing near {date.date()}")
    common = listing[listing.index.str.endswith("0")]
    common = common.loc[(common["Close"] * common["Stocks"]).nlargest(3 * KEEP).index]
    rows = [{"ticker": r.Index, "market": marcap.MARKETS[r.Market], "stocks": r.Stocks} for r in common.itertuples()]
    close = yf.download([symbol(r) for r in rows], start=date.date().isoformat(), auto_adjust=False, progress=False,
                        end=(date + pd.Timedelta(days=1)).date().isoformat(), threads=False)["Close"].iloc[0]
    if close.notna().sum() < len(rows) - 1:
        raise RuntimeError(f"Yahoo has {close.notna().sum()} of {len(rows)} closes for {date.date()}")
    return top([{"ticker": r["ticker"], "market": r["market"], "mcap": int(r["stocks"] * close[symbol(r)])}
                for r in rows if pd.notna(close[symbol(r)])])


def split_basis(counts: pd.Series, splits: pd.Series) -> pd.Series:
    """Restate share counts known on each date in today's split basis (splits after that date)."""
    events = splits[splits > 0]
    return counts * [float(events[events.index > d].prod()) for d in counts.index]


def sec_diluted_shares(ticker: str) -> pd.Series:
    """Weighted diluted shares from 10-Q/10-K, indexed by filing date: the date the count became public."""
    ciks = requests.get("https://www.sec.gov/files/company_tickers.json", headers=SEC_HEADERS, timeout=30).json()
    cik = next(v["cik_str"] for v in ciks.values() if v["ticker"] == ticker)
    url = f"https://data.sec.gov/api/xbrl/companyconcept/CIK{cik:010d}/us-gaap/WeightedAverageNumberOfDilutedSharesOutstanding.json"
    facts = requests.get(url, headers=SEC_HEADERS, timeout=30).json()["units"]["shares"]
    latest: dict[str, dict] = {}
    for f in facts:
        if f.get("form") in ("10-Q", "10-K") and f["end"] >= latest.get(f["accn"], {"end": ""})["end"]:
            latest[f["accn"]] = f
    return pd.Series({pd.Timestamp(f["filed"]): float(f["val"]) for f in latest.values()}).sort_index()


def us_members(dates: dict[str, pd.Timestamp]) -> dict[str, list[dict]]:
    """Market caps over US_POOL. Share counts: yfinance history, SEC filings before it starts."""
    import yfinance as yf
    first = min(dates.values())
    raw = yf.download(list(US_POOL), start=(first - pd.Timedelta(days=400)).date().isoformat(),
                      end=(max(dates.values()) + pd.Timedelta(days=1)).date().isoformat(),
                      auto_adjust=False, actions=True, progress=False, threads=False)
    close, splits = raw["Close"], raw["Stock Splits"].fillna(0)
    shares: dict[str, pd.Series] = {}
    for ticker in US_POOL:
        counts = yf.Ticker(ticker).get_shares_full(start=(first - pd.Timedelta(days=400)).date().isoformat())
        counts = pd.Series(dtype=float) if counts is None else counts.astype(float)
        if not counts.empty:
            counts.index = pd.DatetimeIndex(counts.index).tz_localize(None).normalize()
            counts = counts[~counts.index.duplicated(keep="last")].sort_index()
        if counts.empty or counts.index[0] > first:
            sec = sec_diluted_shares(ticker)
            sec = sec[sec.index < (counts.index[0] if not counts.empty else pd.Timestamp.max)]
            counts = pd.concat([sec, counts]).sort_index()
        shares[ticker] = split_basis(counts, splits[ticker])
    out = {}
    for month, date in dates.items():
        rows = []
        for ticker in US_POOL:
            known = shares[ticker].loc[:date]
            px = close[ticker].loc[:date].dropna()
            if known.empty or px.empty or (date - px.index[-1]).days > 7:
                continue
            recent = known.loc[date - pd.Timedelta(days=90):]  # yfinance repeats and revises counts; take the recent median
            count = float(recent.median()) if not recent.empty else float(known.iloc[-1])
            rows.append({"ticker": ticker, "market": "US", "mcap": int(count * float(px.iloc[-1]))})
        out[month] = top(rows)
    return out


# ── indices ──────────────────────────────────────────────────────────────────

def symbol(member: dict) -> str:
    return {"KOSPI": f"{member['ticker']}.KS", "KOSDAQ": f"{member['ticker']}.KQ"}.get(member["market"], member["ticker"])


def equal_weight_nav(snapshots: list[dict], prices: pd.DataFrame, calendar: pd.DatetimeIndex, label: str) -> pd.Series:
    """Hold the top TOP_N of each snapshot in equal weight from its close to the next snapshot's close."""
    prices = prices.reindex(calendar)
    latest = [symbol(m) for m in snapshots[-1]["members"][:TOP_N]]
    quoted = prices.reindex(columns=latest).notna().sum(axis=1)
    calendar = calendar[:np.flatnonzero(quoted >= MIN_PRICED)[-1] + 1] if (quoted >= MIN_PRICED).any() else calendar
    prices = prices.loc[calendar].ffill()  # a late vendor leaves the last sessions out instead of flat
    level, parts = 1.0, []
    for i, snap in enumerate(snapshots):
        start = pd.Timestamp(snap["date"])
        end = pd.Timestamp(snapshots[i + 1]["date"]) if i + 1 < len(snapshots) else calendar[-1]
        window = prices.loc[start:end]
        members = [symbol(m) for m in snap["members"][:TOP_N]]
        base = window.reindex(columns=members).iloc[0]
        priced = [m for m in members if pd.notna(base[m])]
        if len(priced) < MIN_PRICED:
            raise RuntimeError(f"{label} {snap['month']}: {len(priced)} of {TOP_N} members have a price")
        if len(priced) < len(members):
            print(f"  {label} {snap['month']}: no price for {sorted(set(members) - set(priced))}, equal weight over {len(priced)}")
        nav = level * (window[priced] / base[priced]).mean(axis=1)
        parts.append(nav if not parts else nav.iloc[1:])
        level = float(nav.iloc[-1])
    return pd.concat(parts)


def adjusted_closes(symbols: list[str], start: pd.Timestamp, end: dt.date, label: str) -> pd.DataFrame:
    import yfinance as yf
    raw = yf.download(symbols, start=start.date().isoformat(), end=(end + dt.timedelta(days=1)).isoformat(),
                      auto_adjust=True, progress=False, threads=False)
    for ticker in symbols:  # bronze keeps one frame per ticker, as the vendor returned it
        record_raw_prices("yfinance", f"BENCH_{ticker}", raw.xs(ticker, axis=1, level=1), library="yfinance",
                          request={"ticker": ticker, "start": start.date().isoformat(), "end": end.isoformat(), "adjusted": True})
    close = raw["Close"]
    close.index = pd.DatetimeIndex(close.index).tz_localize(None)
    return close


def top10(region: str, calendar: pd.DatetimeIndex, end: dt.date) -> pd.Series:
    dates = month_ends(calendar)
    known = load_snapshots(region)
    missing = {m: d for m, d in dates.items() if m not in known}
    if missing:
        print(f"  {region}: ranking {len(missing)} month-ends", flush=True)
        try:
            if region == "kr":
                for month, date in missing.items():
                    write_snapshot(region, month, date, kr_members(date), "KRX share count (FinanceData/fdr_krx_data_cache) x close (yfinance)")
            else:
                for month, members in us_members(missing).items():
                    write_snapshot(region, month, missing[month], members, "shares outstanding (yfinance, SEC before it) x close")
        except Exception as exc:  # the vendor is down: keep the last members until it answers again
            print(f"::warning::{region} top-10 ranking failed ({type(exc).__name__}); holding the last members", flush=True)
        known = load_snapshots(region)
    snapshots = [known[m] for m in sorted(known) if m in dates]
    behind = len(dates) - len(snapshots)
    if behind > MAX_MONTHS_BEHIND or [s["month"] for s in snapshots] != sorted(dates)[:len(snapshots)]:
        raise RuntimeError(f"{region} top-10 membership is {behind} month-ends behind or has a gap")
    symbols = sorted({symbol(m) for s in snapshots for m in s["members"][:TOP_N]})
    prices = adjusted_closes(symbols, pd.Timestamp(snapshots[0]["date"]) - pd.Timedelta(days=10), end, f"{region.upper()}_TOP10")
    return equal_weight_nav(snapshots, prices, calendar[calendar >= pd.Timestamp(snapshots[0]["date"])], f"{region.upper()}_TOP10")


def main() -> int:
    etfs = {name: _fetch_index_yf(ticker, cache) for name, (ticker, cache) in ETFS.items()}
    kr_calendar, us_calendar = etfs["KOSPI200"].index, etfs["SP500"].index
    series = {**etfs,
              "US_TOP10": top10("us", us_calendar, closed_bar_end("US")),
              "KR_TOP10": top10("kr", kr_calendar, closed_bar_end("KR"))}
    start = min(pd.Timestamp(load_snapshots(r)[FIRST_MONTH]["date"]) for r in ("kr", "us"))
    frame = pd.DataFrame({name: s.loc[s.index >= start] for name, s in series.items()})[COLUMNS]
    frame = frame / frame.apply(lambda c: c.dropna().iloc[0])
    for name in COLUMNS:
        market = "US" if name in US_COLUMNS else "KR"
        last = frame[name].dropna().index[-1].date()
        if (closed_bar_end(market) - last).days > STALE_DAYS:
            raise RuntimeError(f"benchmark {name} is stale: last bar {last}")
    lake.GOLD_BENCHMARKS.parent.mkdir(parents=True, exist_ok=True)
    frame.round(6).to_csv(lake.GOLD_BENCHMARKS, index_label="date")
    flush_bronze()
    print(f"benchmarks: {len(frame)} sessions {frame.index[0].date()} – {frame.index[-1].date()}; "
          + ", ".join(f"{c} {frame[c].dropna().iloc[-1]:.2f}x" for c in COLUMNS))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
