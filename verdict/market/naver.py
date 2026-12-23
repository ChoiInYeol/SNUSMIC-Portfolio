"""Minute and daily bars, RS scores and industry trends from the private naver-stock repository. Research only.

    uv run va naver             # download the newest database, print two tables, open the screen
    uv run va naver --backtest  # also rerun verdict/market/backtest.py (downloads the daily history)
    uv run va naver --offline   # use the copies already in cache/naver
    uv run va naver --publish   # also write data/gold/market, which the website shows
    uv run va naver --auto    # refresh-daily: publish only what a newer release changes

The screen is one local file, cache/naver/screen.html.

A GitHub Actions job in naver-stock loads about 1,000 Korean and 1,000 US shares every evening and keeps the
database in its releases. The rows are Naver's, so prices, minute bars and volumes stay in the git-ignored
cache/naver: never write them, or anything that lets a reader rebuild them, into data/ or apps/web/data, which
are public. publish() writes only what this project computes from them (RS, industry trends, period returns,
backtest results), field by field. The daily publish steps do not read this module: refresh-daily runs
`--auto` as a step of its own, with a read-only token, and goes on with the old market data if it fails.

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
import datetime as dt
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
import webbrowser
from contextlib import closing
from pathlib import Path

import pandas as pd

from verdict import lake
from verdict.prices.calendars import SPECIAL_HOURS
from verdict.prices.store import replace_atomic

REPO = "ChoiInYeol/naver-stock"
DB = lake.NAVER_CACHE / "tables.sqlite"
HISTORY = lake.NAVER_CACHE / "history.sqlite"  # daily bars since 2016, for backtests; loaded only on demand
INDEX = lake.NAVER_CACHE / "index.sqlite"      # past members and levels of the KOSPI 200 and KOSDAQ 150
BACKTEST = lake.NAVER_CACHE / "backtest.json"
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


def pull(target: Path) -> str:
    """Download the newest copy of one database. Returns its name."""
    newest_name = newest(target)
    stamp = target.with_suffix(".version")
    if target.exists() and stamp.exists() and stamp.read_text(encoding="utf-8") == newest_name:
        return newest_name
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as folder:
        _gh("release", "download", _release(target), "--pattern", newest_name, "--dir", folder)
        fresh = Path(folder) / target.name
        with lzma.open(Path(folder) / newest_name) as source, fresh.open("wb") as out:
            shutil.copyfileobj(source, out, 1 << 20)
        os.replace(fresh, target)
    stamp.write_text(newest_name, encoding="utf-8")
    _codes.cache_clear()
    return newest_name


def _read(query: str, *params: object, path: Path | None = None) -> pd.DataFrame:
    path = path or DB
    if not path.exists():
        raise FileNotFoundError(f"{path} is missing; run: uv run va naver --backtest")
    with closing(sqlite3.connect(path)) as db:
        return pd.read_sql_query(query, db, params=params)


def ticker(code: str) -> str:
    """Naver's US symbol as this repo spells it: MU.O -> MU, BRKb -> BRK-B. Korean codes are the same."""
    name = code.split(".")[0]
    return re.sub(r"^([A-Z]+)([a-z])$", lambda m: f"{m[1]}-{m[2].upper()}", name)


@functools.cache
def _codes(market: str) -> dict[str, str]:
    return {ticker(code): code for code in _read("SELECT DISTINCT code FROM bars_1d WHERE market = ?", market)["code"]}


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
    bars = _read("SELECT time, open, high, low, close, volume FROM bars_5m WHERE market = ? AND code = ? ORDER BY time", market, code)
    bars.index = pd.DatetimeIndex(pd.to_datetime(bars.pop("time"), utc=True), name="time").tz_convert(TIMEZONES[market])
    days, clock = bars.index.strftime("%Y-%m-%d"), bars.index.strftime("%H:%M")
    hours = {day: session(market, day) for day in days.unique()}
    bars = bars[[hours[day][0] <= time <= hours[day][1] for day, time in zip(days, clock)]].astype(float)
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


def _nightly(market: str) -> pd.DataFrame:
    prices = ["open", "high", "low", "close"]
    bars = _read("SELECT code, date, open, high, low, close, volume, adj_close FROM bars_1d WHERE market = ?", market)
    ratio = bars.pop("adj_close") / bars["close"]
    bars[prices] = bars[prices].mul(ratio, axis=0)
    bars["volume"] /= ratio
    return bars


def _long(market: str) -> pd.DataFrame:
    """bars_1d_long from a column store made beside the database the first time: a tenth of the time to read."""
    import polars as pl
    store = HISTORY.with_suffix(".parquet")
    if not store.exists() or store.stat().st_mtime < HISTORY.stat().st_mtime:
        rows = _read("SELECT market, code, date, open, high, low, close, volume FROM bars_1d_long ORDER BY market, code, date", path=HISTORY)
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
    return _read(f"SELECT t.* FROM {table} t JOIN (SELECT market, max(date) AS date FROM {table} GROUP BY market) n ON t.market = n.market AND t.date = n.date")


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
        for trade in group.itertuples():
            opened = pd.Timedelta(session(market, trade.date)[0] + ":00")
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


def screen(book: dict) -> Path:
    """Write the private page: holdings with 30-minute bars, industries, RS ranking and the last backtest."""
    held = json.loads(holdings(book).to_json(orient="records", force_ascii=False))
    returns = {(p["market"], p["ticker"]): p["return_pct"] for p in book["positions"]}
    for row in held:
        row["return_pct"] = returns[row["market"], row["ticker"]]
        bars = minutes(row["market"], row["ticker"], 30)
        row["bars"] = None if bars.empty else {
            "time": list(bars.index.strftime("%Y-%m-%d %H:%M")), "close": bars["close"].round(4).tolist()}
    ranked = scores().reset_index().drop(columns=["code"]).sort_values("rs", ascending=False)
    data = {
        "book": {"strategy": book["strategy"], "as_of": book["as_of"]},
        "holdings": held,
        "industries": json.loads(industries().reset_index().to_json(orient="records", force_ascii=False)),
        "scores": json.loads(ranked.to_json(orient="records", force_ascii=False)),
        "backtest": json.loads(BACKTEST.read_text(encoding="utf-8")) if BACKTEST.exists() else None,
    }
    text = json.dumps(data, ensure_ascii=False, allow_nan=False).replace("<", "\\u003c")
    page = Path(__file__).with_name("screen.html").read_text(encoding="utf-8").replace("/*DATA*/", text, 1)
    out = lake.NAVER_CACHE / "screen.html"
    out.write_text(page, encoding="utf-8")
    return out


RS_FIELDS = ("market", "ticker", "name", "industry", "rs", "rs_month_ago", "rs_weighted", "rs_12m", "rs_6m", "rs_3m", "rs_1m",
             "return_1m", "return_3m", "return_12m", "from_high", "size", "earnings", "book", "roe", "growth", "foreign", "dividend")
INDUSTRY_FIELDS = ("market", "industry", "stage", "rs", "rs_month_ago", "return_1m", "return_3m")


def standings() -> pd.DataFrame:
    """Where each share stands in its market, indexed by (market, ticker): its rank by market value (`size`, 1 is the
    largest) and percentiles from 1 to 99, high being cheap (`earnings`, `book`: profit and net worth per won paid),
    profitable (`roe`), growing (`growth`: operating profit), held by foreigners (`foreign`) or paying out (`dividend`).

    Ranks only: the figures themselves are Naver's. A share that lost money has no `earnings` rank. US shares have the
    size and dividend ranks, the only two their list allows.
    """
    korea = _read("SELECT * FROM market_ranking_latest WHERE exchange = 'KRX'").assign(market="KR")
    america = _read("SELECT * FROM us_list_latest").assign(market="US")
    korea["ticker"], america["ticker"] = korea["code"].map(ticker), america["symbol"].map(ticker)
    out = []
    for listed in (korea, america):
        listed = listed.drop_duplicates("ticker").set_index(["market", "ticker"])
        column = lambda name: pd.to_numeric(listed[name], errors="coerce") if name in listed else pd.Series(float("nan"), listed.index)  # noqa: E731
        per, pbr = column("per"), column("pbr")
        out.append(pd.DataFrame({
            "size": column("market_cap").rank(ascending=False, method="first"),
            **{name: _percentile(values) for name, values in {
                "earnings": 1 / per.where(per > 0), "book": 1 / pbr.where(pbr > 0), "roe": column("roe"), "growth": column("operating_profit_growth"),
                "foreign": column("foreign_ratio"), "dividend": column("dividend_yield")}.items()},
        }))
    return pd.concat(out)


def _percentile(values: pd.Series) -> pd.Series:
    """1 (lowest) to 99 (highest) among the shares that have a value."""
    return (1 + 98 * (values.rank(method="min") - 1) / max(values.notna().sum() - 1, 1)).round()


def unranked() -> list[dict]:
    """Name and industry of the Korean shares clubs wrote about that are too small to be ranked."""
    dataset = json.loads(lake.GOLD_REPORT_DATASET.read_text(encoding="utf-8"))
    wanted = {r["ticker"] for r in dataset["records"] if r["market"] == "KR"} - set(scores().loc["KR"].index)
    listed = _read("""SELECT m.code AS ticker, min(m.name) AS name, min(g.name) AS industry FROM market_group_members_latest m
                      JOIN market_groups_latest g ON g.kind = m.kind AND g.group_code = m."group" WHERE m.kind = 'industry' GROUP BY m.code""")
    rows = listed[listed["ticker"].isin(wanted)].sort_values("ticker").assign(market="KR")
    return json.loads(rows[["market", "ticker", "name", "industry"]].to_json(orient="records", force_ascii=False))


def history(backfill: bool = False) -> dict:
    """The weekly history of both markets: the published weeks and those the newest bars add."""
    from verdict.market import history as market_history
    published = json.loads(lake.GOLD_MARKET_HISTORY.read_text(encoding="utf-8")) if lake.GOLD_MARKET_HISTORY.exists() and not backfill else {}
    industry = scores()["industry"].replace("", None)
    return {market: market_history.extended(published.get(market), market_history.weekly(long_daily(market) if backfill else recent_daily(market), industry.loc[market]))
            for market in ("KR", "US")}


COMPLETE = 0.8  # publish only when at least this part of the shares rated last time is rated again


def publish(backfill: bool = False) -> None:
    """Write the computed results the website shows: no price, volume or bar leaves cache/naver."""
    ranked, groups = scores().join(standings()).reset_index(), industries().reset_index()
    ranked["name"] = ranked["name"].where(ranked["name"].fillna("") != "", ranked["ticker"])  # Naver leaves a few US names empty
    ranked = ranked.dropna(subset=["rs"]).sort_values(["market", "rs", "ticker"], ascending=[True, False, True])
    if lake.GOLD_MARKET_RS.exists():
        before = pd.Series([s["market"] for s in json.loads(lake.GOLD_MARKET_RS.read_text(encoding="utf-8"))["stocks"]]).value_counts()
        short = [m for m, n in before.items() if (ranked["market"] == m).sum() < COMPLETE * n]
        if short:  # a load that stopped halfway ranks the shares it has among themselves
            print(f"::warning::{', '.join(short)}: far fewer rated shares than last time, the last publish stands")
            return
    groups = groups.sort_values(["market", "rs", "industry"], ascending=[True, False, True])
    rows = {name: json.loads(frame[list(fields)].to_json(orient="records", force_ascii=False))
            for name, frame, fields in (("stocks", ranked, RS_FIELDS), ("industries", groups, INDUSTRY_FIELDS))}
    source = DB.with_suffix(".version")
    _write_gold(lake.GOLD_MARKET_RS, {"as_of": ranked.groupby("market")["date"].max().to_dict(),
                                      "db": source.read_text(encoding="utf-8") if source.exists() else None, **rows, "unranked": unranked()})
    _write_gold(lake.GOLD_MARKET_STRENGTHS, strengths())
    _write_gold(lake.GOLD_MARKET_HISTORY, history(backfill))
    if INDEX.exists():
        from verdict.market import index_trend
        _write_gold(lake.GOLD_INDEX_TREND, index_trend.now())
    if BACKTEST.exists():
        _write_gold(lake.GOLD_MARKET_TESTS, json.loads(BACKTEST.read_text(encoding="utf-8")))


def strengths() -> dict:
    """Every share's strength per market, for portfolio/ideas.py to rank its own prices against."""
    rated = scores().dropna(subset=["strength"]).groupby("market")
    return {"as_of": rated["date"].max().to_dict(),
            "strengths": {market: sorted(round(float(v), 1) for v in group["strength"]) for market, group in rated}}


def _write_gold(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    replace_atomic(path, lambda fh: json.dump(payload, fh, ensure_ascii=False, separators=(",", ":"), allow_nan=False))
    print(f"  wrote {lake.rel(path)} ({path.stat().st_size // 1024} KB)")


def _published(path: Path, key: str) -> str | None:
    return json.loads(path.read_text(encoding="utf-8")).get(key) if path.exists() else None


def backtest() -> None:
    from verdict.market import backtest as naver_backtest
    result = {"history": HISTORY.with_suffix(".version").read_text(encoding="utf-8"), **naver_backtest.run()}
    BACKTEST.write_text(json.dumps(result, ensure_ascii=False, allow_nan=False), encoding="utf-8")


def auto() -> int:
    """Publish RS when the release holds a newer database, and rerun the backtests when it holds a newer history."""
    fresh_db, fresh_history = newest(DB) != _published(lake.GOLD_MARKET_RS, "db"), newest(HISTORY) != _published(lake.GOLD_MARKET_TESTS, "history")
    if not fresh_db and not fresh_history:
        print("market data is current")
        return 0
    print(pull(DB), pull(INDEX))
    if fresh_history:
        print(pull(HISTORY))
        backtest()
    publish()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--offline", action="store_true", help="use the copies already in cache/naver")
    parser.add_argument("--backtest", action="store_true", help="rerun the RS and industry backtests")
    parser.add_argument("--publish", action="store_true", help="write data/gold/market for the website")
    parser.add_argument("--backfill", action="store_true", help="with --publish: rebuild the weekly history from the long daily one")
    parser.add_argument("--no-open", action="store_true", help="write the screen without opening it")
    parser.add_argument("--auto", action="store_true", help="publish only what a newer release changes (refresh-daily)")
    args = parser.parse_args()
    if args.auto:
        return auto()
    if not args.offline:
        print(pull(DB), pull(INDEX))
        if args.backtest:
            print(pull(HISTORY))
    if args.backtest:
        backtest()
    book = json.loads(lake.GOLD_SOTA_PORTFOLIO.read_text(encoding="utf-8"))
    print(f"\n모델 장부({book['strategy']}, {book['as_of']})의 RS와 업종 추세")
    print(holdings(book).to_string(index=False, na_rep="-"))
    costs = fill_costs(strategy_trades())
    print(f"\n시가 대신 첫 30분 평균가로 체결했다면: 분봉이 있는 매매 {len(costs)}건")
    if len(costs):
        print(costs.groupby(["market", "side"])["cost_pct"].describe()[["count", "mean", "50%", "min", "max"]].round(2).to_string())
        print("양수는 시가 체결보다 불리했다는 뜻이다(%).")
    if args.publish:
        publish(args.backfill)
    page = screen(book)
    print(f"\n화면: {page}")
    if not args.no_open:
        webbrowser.open(page.as_uri())
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    raise SystemExit(main())
