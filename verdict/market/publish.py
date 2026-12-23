"""What may leave the private database, written field by field to data/gold/market: ranks, industry trends, period
returns, the index lists and backtest results. Never a price, a volume or a bar.

It works from the copies in cache/naver, which the `market` lane of `va collect` fetches, and writes only what they
change. Without them the last published values stand.

    uv run va market                # fetch, publish, rewrite the pages (refresh-market, every night)
    uv run va market --backtest     # rerun the lab's tests though the long history is not newer
    uv run va market --backfill     # rebuild the weekly history from the long daily one
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd

from verdict import lake
from verdict.files import replace_atomic
from verdict.market import history, index_trend, naver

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
    korea = naver.read("SELECT * FROM market_ranking_latest WHERE exchange = 'KRX'").assign(market="KR")
    america = naver.read("SELECT * FROM us_list_latest").assign(market="US")
    korea["ticker"], america["ticker"] = korea["code"].map(naver.ticker), america["symbol"].map(naver.ticker)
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
    wanted = {r["ticker"] for r in dataset["records"] if r["market"] == "KR"} - set(naver.scores().loc["KR"].index)
    listed = naver.read("""SELECT m.code AS ticker, min(m.name) AS name, min(g.name) AS industry FROM market_group_members_latest m
                      JOIN market_groups_latest g ON g.kind = m.kind AND g.group_code = m."group" WHERE m.kind = 'industry' GROUP BY m.code""")
    rows = listed[listed["ticker"].isin(wanted)].sort_values("ticker").assign(market="KR")
    return json.loads(rows[["market", "ticker", "name", "industry"]].to_json(orient="records", force_ascii=False))


def weeks(backfill: bool = False) -> dict:
    """The weekly history of both markets: the published weeks and those the newest bars add."""
    published = json.loads(lake.GOLD_MARKET_HISTORY.read_text(encoding="utf-8")) if lake.GOLD_MARKET_HISTORY.exists() and not backfill else {}
    industry = naver.scores()["industry"].replace("", None)
    return {market: history.extended(published.get(market), history.weekly(naver.long_daily(market) if backfill else naver.recent_daily(market), industry.loc[market]))
            for market in ("KR", "US")}


COMPLETE = 0.8  # publish only when at least this part of the shares rated last time is rated again


def ranks(backfill: bool = False) -> dict[Path, dict]:
    """Every rated share, its industry, and a year of both by week. Nothing when the load looks incomplete."""
    ranked, groups = naver.scores().join(standings()).reset_index(), naver.industries().reset_index()
    ranked["name"] = ranked["name"].where(ranked["name"].fillna("") != "", ranked["ticker"])  # Naver leaves a few US names empty
    ranked = ranked.dropna(subset=["rs"]).sort_values(["market", "rs", "ticker"], ascending=[True, False, True])
    if lake.GOLD_MARKET_RS.exists():
        before = pd.Series([s["market"] for s in _published(lake.GOLD_MARKET_RS)["stocks"]]).value_counts()
        short = [m for m, n in before.items() if (ranked["market"] == m).sum() < COMPLETE * n]
        if short:  # a load that stopped halfway ranks the shares it has among themselves
            print(f"::warning::{', '.join(short)}: far fewer rated shares than last time, the last publish stands")
            return {}
    groups = groups.sort_values(["market", "rs", "industry"], ascending=[True, False, True])
    rows = {name: json.loads(frame[list(fields)].to_json(orient="records", force_ascii=False))
            for name, frame, fields in (("stocks", ranked, RS_FIELDS), ("industries", groups, INDUSTRY_FIELDS))}
    return {
        lake.GOLD_MARKET_RS: {"as_of": ranked.groupby("market")["date"].max().to_dict(), "db": naver.version(naver.DB), **rows, "unranked": unranked()},
        lake.GOLD_MARKET_STRENGTHS: strengths(),
        lake.GOLD_MARKET_HISTORY: weeks(backfill),
    }


def strengths() -> dict:
    """Every share's strength per market, for portfolio/ideas.py to rank its own prices against."""
    rated = naver.scores().dropna(subset=["strength"]).groupby("market")
    return {"as_of": rated["date"].max().to_dict(),
            "strengths": {market: sorted(round(float(v), 1) for v in group["strength"]) for market, group in rated}}


def changes(backfill: bool = False, backtests: bool = False) -> dict[Path, dict]:
    """What the copies in cache/naver change, by file: all of it worked out before any of it is written.

    Ranks and tests follow the release they were made from. The index lists also move with the evening's price batch, so
    they are made every time; an older copy never replaces the lists of a later close.
    """
    out: dict[Path, dict] = {}
    if backfill or naver.version(naver.DB) != _published(lake.GOLD_MARKET_RS).get("db", ""):  # "": nothing published yet
        out |= ranks(backfill)
    if naver.INDEX.exists():
        trend, before = index_trend.now(), _published(lake.GOLD_INDEX_TREND)
        if _closes(trend) >= _closes(before):
            out[lake.GOLD_INDEX_TREND] = trend
    if naver.HISTORY.exists() and (backtests or naver.version(naver.HISTORY) != _published(lake.GOLD_MARKET_TESTS).get("history")):
        from verdict.market import backtest
        out[lake.GOLD_MARKET_TESTS] = {"history": naver.version(naver.HISTORY), **backtest.run()}
    return out


def _published(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def _closes(trend: dict) -> str:
    """The close an index_trend.json was decided on: the oldest of its indexes."""
    return min((one["as_of"] for one in trend.get("indexes", {}).values()), default="")


def main() -> int:
    parser = argparse.ArgumentParser(prog="va market", description=__doc__.split("\n\n")[0])
    parser.add_argument("--backfill", action="store_true", help="rebuild the weekly history from the long daily one")
    parser.add_argument("--backtest", action="store_true", help="rerun the lab's tests though the long history is not newer")
    args = parser.parse_args()
    if not naver.DB.exists():
        print("::warning::no private market data here; ranks, industries and index lists stay as last published")
        return 0
    for path, payload in changes(args.backfill, args.backtest).items():
        path.parent.mkdir(parents=True, exist_ok=True)
        replace_atomic(path, lambda fh, payload=payload: json.dump(payload, fh, ensure_ascii=False, separators=(",", ":"), allow_nan=False))
        print(f"  wrote {lake.rel(path)} ({path.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
