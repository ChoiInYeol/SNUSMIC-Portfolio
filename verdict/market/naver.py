"""Read the private naver-stock database: minute and daily bars, RS scores, industries. Research only.

A job in naver-stock loads about 1,000 Korean and 1,000 American shares every evening and keeps the database in its
releases; main(), the `market` lane of `va collect`, fetches the newest copies into the git-ignored cache/naver. The rows
are Naver's: never write them, or anything a reader could rebuild them from, into data/ or apps/web/data, which are
public. publish.py writes what may be.
Only publish.py and the price batch, which asks who is in an index, read it in the daily refresh; both go on without it.

    naver.minutes("KR", "005930", 30)   # regular session, exchange-local start times
    naver.scores()                      # RS 1-99 and industry per share, by (market, ticker)
    naver.industries()                  # median RS and stage (주도/둔화/개선/부진) per industry

Korean bars start on 2026-12-09, American ones on 2026-11-16; nothing older can be downloaded. The first American bar
opens at the first trade, not the official open (0.07% apart in the median, 1.7% at the 99th percentile), and the closing
auction prints in the 16:00 bar, outside the session returned here.
"""
from __future__ import annotations

import datetime as dt
import functools
import json
import lzma
import os
import re
import shutil
import sqlite3
import subprocess
import tempfile
from contextlib import closing
from pathlib import Path

import pandas as pd

from verdict import lake
from verdict.prices.calendars import SPECIAL_HOURS

REPO = "ChoiInYeol/naver-stock"
DB = lake.NAVER_CACHE / "tables.sqlite"
HISTORY = lake.NAVER_CACHE / "history.sqlite"  # daily bars since 2016, for backtests; loaded only on demand
INDEX = lake.NAVER_CACHE / "index.sqlite"      # past members and levels of the KOSPI 200 and KOSDAQ 150
BREAKS = Path(__file__).with_name("breaks.json")
TIMEZONES = {"KR": "Asia/Seoul", "US": "America/New_York"}
# First and last bar of the regular session, by start time. Korea's last bar is the closing auction.
SESSIONS = {"KR": ("09:00", "15:30"), "US": ("09:30", "15:55")}
BAR = pd.Timedelta(minutes=5)
MAX_BASIS_GAP = 0.005  # a larger gap to the adjusted daily close means a split, not rounding


def _gh(*args: str) -> str:
    return subprocess.run(["gh", *args, "-R", REPO], check=True, stdout=subprocess.PIPE, encoding="utf-8").stdout


def _release(target: Path) -> str:
    return {DB.name: "db", HISTORY.name: "history", INDEX.name: "index"}[target.name]


def newest(target: Path) -> str:
    """The name of the newest copy of one database in its release (GitHub CLI login or GH_TOKEN)."""
    assets = json.loads(_gh("release", "view", _release(target), "--json", "assets"))["assets"]
    return max(a["name"] for a in assets if a["name"].startswith(target.stem))


def version(target: Path) -> str | None:
    """The name in the release of the copy in cache/naver."""
    stamp = target.with_suffix(".version")
    return stamp.read_text(encoding="utf-8") if target.exists() and stamp.exists() else None


def pull(target: Path) -> str:
    """Download the newest copy of one database. Returns its name."""
    newest_name = newest(target)
    if version(target) == newest_name:
        return newest_name
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as folder:
        _gh("release", "download", _release(target), "--pattern", newest_name, "--dir", folder)
        fresh = Path(folder) / target.name
        with lzma.open(Path(folder) / newest_name) as source, fresh.open("wb") as out:
            shutil.copyfileobj(source, out, 1 << 20)
        os.replace(fresh, target)
    target.with_suffix(".version").write_text(newest_name, encoding="utf-8")
    _codes.cache_clear()
    return newest_name


def read(query: str, *params: object, path: Path | None = None) -> pd.DataFrame:
    path = path or DB
    if not path.exists():
        raise FileNotFoundError(f"{path} is missing; run: uv run va market")
    with closing(sqlite3.connect(path)) as db:
        return pd.read_sql_query(query, db, params=params)


def ticker(code: str) -> str:
    """Naver's US symbol as this repo spells it: MU.O -> MU, BRKb -> BRK-B. Korean codes are the same."""
    name = code.split(".")[0]
    return re.sub(r"^([A-Z]+)([a-z])$", lambda m: f"{m[1]}-{m[2].upper()}", name)


@functools.cache
def _codes(market: str) -> dict[str, str]:
    return {ticker(code): code for code in read("SELECT DISTINCT code FROM bars_1d WHERE market = ?", market)["code"]}


def session(market: str, day: str) -> tuple[str, str]:
    """First and last bar of that day's regular session: later on exam days, shorter before US holidays."""
    hours = SPECIAL_HOURS.get((market, dt.date.fromisoformat(day)))
    if hours is None:
        return SESSIONS[market]
    last = pd.Timestamp.combine(dt.date.fromisoformat(day), hours[1]) - (BAR if market == "US" else 0 * BAR)
    return f"{hours[0]:%H:%M}", f"{last:%H:%M}"


def minutes(market: str, symbol: str, interval: int = 5) -> pd.DataFrame:
    """Regular-session bars of `interval` minutes, counted from the open; empty when the share is not loaded."""
    code = _codes(market).get(symbol, "")
    bars = read("SELECT time, open, high, low, close, volume FROM bars_5m WHERE market = ? AND code = ? ORDER BY time", market, code)
    bars.index = pd.DatetimeIndex(pd.to_datetime(bars.pop("time"), utc=True), name="time").tz_convert(TIMEZONES[market])
    days, clock = bars.index.strftime("%Y-%m-%d"), bars.index.strftime("%H:%M")
    hours = {day: session(market, day) for day in days.unique()}
    bars = bars[[hours[day][0] <= time <= hours[day][1] for day, time in zip(days, clock)]].astype(float)
    if bars.empty:
        return bars
    if market == "KR":  # bars stored before a split keep the old basis; naver-stock rescales only US ones
        daily = read("SELECT date, adj_close FROM bars_1d WHERE market = ? AND code = ?", market, code).set_index("date")["adj_close"]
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


def _nightly(market: str) -> pd.DataFrame:
    prices = ["open", "high", "low", "close"]
    bars = read("SELECT code, date, open, high, low, close, volume, adj_close FROM bars_1d WHERE market = ?", market)
    ratio = bars.pop("adj_close") / bars["close"]
    bars[prices] = bars[prices].mul(ratio, axis=0)
    bars["volume"] /= ratio
    return bars


def _long(market: str) -> pd.DataFrame:
    """bars_1d_long from a column store made beside the database the first time: a tenth of the time to read."""
    import polars as pl
    store = HISTORY.with_suffix(".parquet")
    if not store.exists() or store.stat().st_mtime < HISTORY.stat().st_mtime:
        rows = read("SELECT market, code, date, open, high, low, close, volume FROM bars_1d_long ORDER BY market, code, date", path=HISTORY)
        fresh = store.with_suffix(".tmp")
        pl.from_pandas(rows).write_parquet(fresh, compression="zstd")
        os.replace(fresh, store)
    return pl.scan_parquet(store).filter(pl.col("market") == market).drop("market").collect(engine="streaming").to_pandas()


def recent_daily(market: str) -> pd.DataFrame:
    """The nightly table's last 300 sessions or so, adjusted for splits, indexed by (date, ticker)."""
    bars = _nightly(market)
    bars["ticker"] = bars.pop("code").map(ticker)
    bars["date"] = pd.to_datetime(bars["date"])
    bars[["open", "high", "low"]] = bars[["open", "high", "low"]].where(bars[["open", "high", "low"]] > 0)
    return bars[bars["close"] > 0].set_index(["date", "ticker"]).sort_index()


def long_daily(market: str) -> pd.DataFrame:
    """Daily bars since 2016 adjusted for splits (not dividends), indexed by (date, ticker).

    The long history supplies the past and the nightly table the last 300 sessions. Only the nightly one has
    Korea's regular-session close; the long one includes the after-market there, 0.2% away on average. A share
    that split after the long history was loaded is rescaled to the nightly prices. Days without trading come
    as zero prices and are left out. breaks.json corrects the days found wrong against other sources.
    """
    prices = ["open", "high", "low", "close"]
    old = _long(market)
    new = _nightly(market)
    old, new = old.set_index(["code", "date"]), new.set_index(["code", "date"])
    basis = (new["open"] / old["open"].where(old["open"] > 0)).groupby("code").median()
    basis = basis.where((basis - 1).abs() > MAX_BASIS_GAP, 1.0).reindex(old.index.get_level_values("code")).to_numpy()
    old[prices] = old[prices].mul(basis, axis=0)
    old["volume"] /= basis
    bars = pd.concat([old[~old.index.isin(new.index)], new]).reset_index()
    codes = bars.pop("code")
    bars["ticker"] = codes.map({code: ticker(code) for code in codes.unique()})
    bars[["open", "high", "low"]] = bars[["open", "high", "low"]].where(bars[["open", "high", "low"]] > 0)
    bars = bars[bars["close"] > 0].sort_values(["ticker", "date"], ignore_index=True)

    breaks = json.loads(BREAKS.read_text(encoding="utf-8"))
    for symbol, first in breaks["first"].get(market, {}).items():
        bars = bars[(bars["ticker"] != symbol) | (bars["date"] >= first)]
    for symbol, days in breaks["ratios"].get(market, {}).items():
        own = bars[bars["ticker"] == symbol]
        for day, true in days.items():
            before = own.index[own["date"] < day]
            if not len(before) or day not in set(own["date"]):
                continue
            # 1 when Naver has corrected the day since.
            factor = own.loc[own["date"] == day, "close"].iloc[0] / bars.at[before[-1], "close"] / true
            bars.loc[before, prices] *= factor
            bars.loc[before, "volume"] /= factor
    bars["date"] = pd.to_datetime(bars["date"])
    return bars.set_index(["date", "ticker"]).sort_index()


def scores() -> pd.DataFrame:
    """The newest RS scores of both markets."""
    return _latest("rs_scores").assign(ticker=lambda d: d["code"].map(ticker)).set_index(["market", "ticker"])


def industries() -> pd.DataFrame:
    return _latest("industry_trends").set_index(["market", "industry"])


def _latest(table: str) -> pd.DataFrame:
    # Joined, not looked up per row: the table has no index, and a lookup reads all of it for every row it holds.
    return read(f"SELECT t.* FROM {table} t JOIN (SELECT market, max(date) AS date FROM {table} GROUP BY market) n ON t.market = n.market AND t.date = n.date")


def main() -> int:
    """Fetch what the publish step reads: the day's database, the index lists, and the long history when it is newer than the tests made from it."""
    tested = json.loads(lake.GOLD_MARKET_TESTS.read_text(encoding="utf-8")).get("history") if lake.GOLD_MARKET_TESTS.exists() else None
    print(pull(DB), pull(INDEX))
    if newest(HISTORY) != tested:
        print(pull(HISTORY))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
