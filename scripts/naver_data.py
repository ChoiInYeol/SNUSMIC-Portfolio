"""Five-minute bars, RS scores and industry trends from the private naver-stock repository. Research only.

    uv run scripts/va.py naver             # download the newest database, then print the two tables below
    uv run scripts/va.py naver --offline   # use the copy already in cache/naver

A GitHub Actions job in naver-stock loads about 1,000 Korean and 1,000 US shares every evening and keeps the
database in its releases. The rows are Naver's, so they stay in the git-ignored cache/naver: never write them,
or anything that lets a reader rebuild them, into data/ or apps/web/data, which are public. No publish step
reads this module.

    import naver_data as nd
    nd.minutes("KR", "005930", 30)   # regular session, open/high/low/close/volume, exchange-local start times
    nd.scores()                      # RS 1-99 and industry per share, indexed by (market, ticker)
    nd.industries()                  # median RS and stage (주도/둔화/개선/부진) per industry

Limits: Korean bars start on 2026-12-09 and US bars on 2026-11-16; nothing older can be downloaded. The
first US bar opens at the first trade, not the official opening price (median difference 0.07%, 1.7% at the
99th percentile), and the closing auction prints in the 16:00 bar, outside the session returned here.
"""
from __future__ import annotations

import argparse
import functools
import json
import lzma
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import closing
from pathlib import Path

import pandas as pd

import lake

REPO = "ChoiInYeol/naver-stock"
DB = lake.NAVER_CACHE / "tables.sqlite"
TIMEZONES = {"KR": "Asia/Seoul", "US": "America/New_York"}
# First and last bar of the regular session, by start time. Korea's last bar is the closing auction.
SESSIONS = {"KR": ("09:00", "15:30"), "US": ("09:30", "15:55")}
MAX_BASIS_GAP = 0.005  # a larger gap to the adjusted daily close means a split, not rounding


def pull() -> str:
    """Download the newest database with the GitHub CLI's login. Returns its name."""
    def gh(*args: str) -> str:
        return subprocess.run(["gh", *args, "-R", REPO], check=True, stdout=subprocess.PIPE, encoding="utf-8").stdout

    assets = json.loads(gh("release", "view", "db", "--json", "assets"))["assets"]
    newest = max(a["name"] for a in assets if a["name"].startswith("tables-"))
    stamp = DB.with_name("version.txt")
    if DB.exists() and stamp.exists() and stamp.read_text(encoding="utf-8") == newest:
        return newest
    DB.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=DB.parent) as folder:
        gh("release", "download", "db", "--pattern", newest, "--dir", folder)
        fresh = Path(folder) / DB.name
        with lzma.open(Path(folder) / newest) as source, fresh.open("wb") as target:
            shutil.copyfileobj(source, target, 1 << 20)
        os.replace(fresh, DB)
    stamp.write_text(newest, encoding="utf-8")
    _codes.cache_clear()
    return newest


def _read(query: str, *params: object) -> pd.DataFrame:
    if not DB.exists():
        raise FileNotFoundError(f"{DB} is missing; run: uv run scripts/va.py naver")
    with closing(sqlite3.connect(DB)) as db:
        return pd.read_sql_query(query, db, params=params)


def ticker(code: str) -> str:
    """Naver's US symbol as this repo spells it: MU.O -> MU, BRKb -> BRK-B. Korean codes are the same."""
    name = code.split(".")[0]
    return re.sub(r"^([A-Z]+)([a-z])$", lambda m: f"{m[1]}-{m[2].upper()}", name)


@functools.cache
def _codes(market: str) -> dict[str, str]:
    return {ticker(code): code for code in _read("SELECT DISTINCT code FROM bars_1d WHERE market = ?", market)["code"]}


def minutes(market: str, symbol: str, interval: int = 5) -> pd.DataFrame:
    """Regular-session bars of `interval` minutes, counted from the open; empty when the share is not loaded."""
    code = _codes(market).get(symbol, "")
    bars = _read("SELECT time, open, high, low, close, volume FROM bars_5m WHERE market = ? AND code = ? ORDER BY time", market, code)
    bars.index = pd.DatetimeIndex(pd.to_datetime(bars.pop("time"), utc=True), name="time").tz_convert(TIMEZONES[market])
    bars = bars.between_time(*SESSIONS[market]).astype(float)
    if bars.empty:
        return bars
    if market == "KR":  # bars stored before a split keep the old basis; naver-stock rescales only US ones
        daily = _read("SELECT date, adj_close FROM bars_1d WHERE market = ? AND code = ?", market, code).set_index("date")["adj_close"]
        day = pd.Index(bars.index.strftime("%Y-%m-%d"))
        ratio = daily.reindex(day).to_numpy() / bars["close"].groupby(day).transform("last").to_numpy()
        ratio = pd.Series(ratio, index=bars.index).where(lambda r: (r - 1).abs() > MAX_BASIS_GAP, 1.0)  # NaN -> 1
        bars[["open", "high", "low", "close"]] = bars[["open", "high", "low", "close"]].mul(ratio, axis=0)
        bars["volume"] /= ratio
    if interval == 5:
        return bars
    opened = pd.Timedelta(SESSIONS[market][0] + ":00")
    out = bars.resample(f"{interval}min", origin="start_day", offset=opened).agg(
        {"open": "first", "high": "max", "low": "min", "close": "last", "volume": "sum"})
    return out.dropna(subset=["close"])


def scores() -> pd.DataFrame:
    """The newest RS scores of both markets."""
    return _latest("rs_scores").assign(ticker=lambda d: d["code"].map(ticker)).set_index(["market", "ticker"])


def industries() -> pd.DataFrame:
    return _latest("industry_trends").set_index(["market", "industry"])


def _latest(table: str) -> pd.DataFrame:
    return _read(f"SELECT * FROM {table} t WHERE date = (SELECT max(date) FROM {table} WHERE market = t.market)")


def holdings(book: dict) -> pd.DataFrame:
    """RS and industry trend of the model book's positions, heaviest first."""
    held = pd.DataFrame(book["positions"])[["market", "ticker", "name", "weight_pct"]]
    rated = held.join(scores()[["industry", "rs", "rs_month_ago"]], on=["market", "ticker"])
    trend = industries()[["stage", "rs"]].rename(columns={"rs": "industry_rs"})
    return rated.join(trend, on=["market", "industry"]).sort_values("weight_pct", ascending=False, ignore_index=True)


def fill_costs(trades: pd.DataFrame, window: int = 30) -> pd.DataFrame:
    """What trading over the first `window` minutes would have cost against the opening trade, in %.

    `trades` has market, ticker, date (YYYY-MM-DD) and side (buy/sell). Positive is worse than the open. The
    average weights each bar's (high + low + close) / 3 by its volume. Trades without bars that day are left out.
    """
    rows = []
    for (market, symbol), group in trades.groupby(["market", "ticker"]):
        bars = minutes(market, symbol)
        days = pd.Index(bars.index.strftime("%Y-%m-%d"))
        opened = pd.Timedelta(SESSIONS[market][0] + ":00")
        for trade in group.itertuples():
            day = bars[days == trade.date]
            first = day[day.index - day.index.normalize() < opened + pd.Timedelta(minutes=window)]
            if first.empty or not first["volume"].sum() > 0:
                continue
            price = first[["high", "low", "close"]].mean(axis=1)
            average = (price * first["volume"]).sum() / first["volume"].sum()
            change = 100 * (average / first["open"].iloc[0] - 1)
            rows.append({"market": market, "ticker": symbol, "date": trade.date, "side": trade.side,
                         "open": first["open"].iloc[0], "average": average,
                         "cost_pct": change if trade.side == "buy" else -change})
    return pd.DataFrame(rows, columns=["market", "ticker", "date", "side", "open", "average", "cost_pct"])


def strategy_trades() -> pd.DataFrame:
    """Every buy and sell of the published strategies, once each."""
    parts = []
    for path in sorted(lake.GOLD_STRATEGY_TRADES.glob("*.csv")):
        ledger = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
        for column, side in (("매수일", "buy"), ("매도일", "sell")):
            parts.append(ledger[["시장", "티커", column]].set_axis(["market", "ticker", "date"], axis=1).assign(side=side))
    return pd.concat(parts).dropna().drop_duplicates(ignore_index=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--offline", action="store_true", help="use the copy already in cache/naver")
    if not parser.parse_args().offline:
        print(pull())
    book = json.loads(lake.GOLD_SOTA_PORTFOLIO.read_text(encoding="utf-8"))
    print(f"\n모델 장부({book['strategy']}, {book['as_of']})의 RS와 업종 추세")
    print(holdings(book).to_string(index=False, na_rep="-"))
    costs = fill_costs(strategy_trades())
    print(f"\n시가 대신 첫 30분 평균가로 체결했다면: 분봉이 있는 매매 {len(costs)}건")
    if len(costs):
        print(costs.groupby(["market", "side"])["cost_pct"].describe()[["count", "mean", "50%", "min", "max"]].round(2).to_string())
        print("양수는 시가 체결보다 불리했다는 뜻이다(%).")
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    raise SystemExit(main())
