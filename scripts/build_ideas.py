"""Write data/gold/portfolio/ideas.json: what a reader could buy at the next open, with prices to size it by.

Three lists, each with its own sizing (share of the money given to that method):

- signal   the adopted strategy's pending buys: a club's buy report enters at the next open, at 5% of the account,
           with the chandelier stop of the last close.
- reports  shares with a club buy report in the last 18 months that pass Minervini's trend template with RS of 70
           or more, strongest first. Ten slots, 10% each: what the slot rule on /lab would fill today.
- us       the same rule over the large US shares.

The last two ignore the signals. Both beat their index in the /lab backtest, which travels with the list as its
evidence; the same rule over the large Korean shares lost to the index, so there is no such list.
Prices are the pipeline's own (never Naver's). The market's strengths and the US pool come from the last
naver-stock load (data/gold/market/leaders.json); trend and strength are worked out again on today's prices.

    uv run python scripts/build_ideas.py
"""
from __future__ import annotations

import datetime as dt
import json
import sys

import numpy as np
import pandas as pd

import idea_record
import lake
from backtest.config import POSITION_WEIGHT
from backtest.slots import STOP
from backtest.trend import REPORT_MONTHS, RS_FLOOR, YEAR, strength, template
from backtest.warehouse import load_prices
from lake_prices import replace_atomic

SLOTS = 10
STALE_DAYS = 7  # a share whose last bar is older is halted or delisted
RULE = "한 종목 한 칸/25% 강하면"  # the row of tests.json the two lists follow
CHANDELIER = lake.ROOT / "scripts" / "backtest" / "chandelier_params.json"
SCHOOLS = {"smic": "SMIC", "star": "STAR", "ewha": "EIA", "yig": "YIG", "kuvic": "KUVIC", "voera": "Voera"}


def _json(path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def quote(market: str, ticker: str, today: dt.date) -> pd.DataFrame | None:
    """The share's bars, or None when it has not traded lately."""
    bars = load_prices(ticker, market)
    if bars is None or bars.empty or (pd.Timestamp(today) - bars.index[-1]).days > STALE_DAYS:
        return None
    return bars


def strong(bars: pd.DataFrame, known: np.ndarray) -> tuple[float, int] | None:
    """(strength, RS) when the share passes the trend template with enough RS today."""
    if len(bars) <= YEAR:
        return None
    close, high, low = (bars[name].to_frame("x") for name in ("close", "high", "low"))
    power = strength(close)["x"].iloc[-1]
    if not np.isfinite(power) or not template(close, high, low)["x"].iloc[-1]:
        return None
    rs = int(1 + round(98 * np.searchsorted(known, power) / max(len(known) - 1, 1)))
    return (float(power), min(rs, 99)) if rs >= RS_FLOOR else None


def item(market: str, ticker: str, name: str, bars: pd.DataFrame, stop: float, reason: str, **more: object) -> dict:
    price = float(bars["close"].iloc[-1])
    return {"market": market, "ticker": ticker, "name": name, "price": round(price, 4), "quote_date": f"{bars.index[-1]:%Y-%m-%d}",
            "stop": round(stop, 4), "reason": reason, **more}


def signals(book: dict, today: dt.date) -> list[dict]:
    params = _json(CHANDELIER)["best_params"]
    atr = {20: "atr20", 42: "atr", 63: "atr63"}[params["atr_period"]]
    out = []
    for buy in book["buy_candidates"]:
        bars = quote(buy["market"], buy["ticker"], today)
        if bars is None or not np.isfinite(bars[atr].iloc[-1]):
            continue
        clubs = ", ".join(SCHOOLS.get(s, s) for s in buy["trigger_schools"])
        out.append(item(buy["market"], buy["ticker"], buy["display_name"], bars,
                        max(bars["close"].iloc[-1] - params["atr_mult"] * bars[atr].iloc[-1], 0),
                        f"{clubs} 매수 리포트 {buy['trigger_reports'][0]['report_date'].replace('-', '.')}", rs=None))
    return out


def leaders(pool: list[dict], known: dict[str, np.ndarray], today: dt.date) -> list[dict]:
    """The strongest SLOTS shares of a pool that the slot rule would buy today."""
    found = []
    for share in pool:
        bars = quote(share["market"], share["ticker"], today)
        rated = None if bars is None else strong(bars, known[share["market"]])
        if rated:
            power, rs = rated
            found.append((power, item(share["market"], share["ticker"], share["name"], bars,
                                      bars["close"].iloc[-1] * (1 - STOP), share["reason"], rs=rs)))
    return [row for _, row in sorted(found, key=lambda pair: -pair[0])[:SLOTS]]


def reported(today: dt.date) -> list[dict]:
    table = pd.read_csv(lake.GOLD_REPORT_PERFORMANCE, encoding="utf-8-sig", dtype={"ticker": str})
    since = (pd.Timestamp(today) - pd.DateOffset(months=REPORT_MONTHS)).strftime("%Y-%m-%d")
    table = table[(table["rating_class"] == "buy") & (table["report_date"] >= since) & table["market"].isin(["KR", "US"])]
    latest = table.sort_values("report_date").drop_duplicates(["market", "ticker"], keep="last")
    return [{"market": r.market, "ticker": r.ticker, "name": r.display_name,
             "reason": f"{SCHOOLS.get(r.school, r.school)} 매수 리포트 {r.report_date.replace('-', '.')}"} for r in latest.itertuples()]


def evidence(tests: dict, pool: str) -> dict:
    slots = tests["slots"][pool]
    row = next(r for r in slots["rows"] if r["key"] == RULE)
    return {"start": slots["start"], "end": slots["end"], "cagr_pct": round(row["cagr"], 1), "mdd_pct": round(row["mdd"], 1),
            "index_cagr_pct": round(slots["index"]["cagr"], 1), "index_mdd_pct": round(slots["index"]["mdd"], 1)}


def build() -> dict:
    book, market, tests = _json(lake.GOLD_SOTA_PORTFOLIO), _json(lake.GOLD_MARKET_LEADERS), _json(lake.GOLD_MARKET_TESTS)
    today = dt.date.fromisoformat(book["as_of"])
    korean = {(s["market"], s["ticker"]): s["name"] for s in _json(lake.GOLD_MARKET_RS)["stocks"]}
    known = {name: np.array(values) for name, values in market["strengths"].items()}
    dollar = pd.read_csv(lake.SILVER_PRICES / "IDX_USDKRW.csv", index_col=0, parse_dates=True)["close"].dropna()
    dollar = dollar[: pd.Timestamp(today)]
    us = [{"market": "US", "ticker": s["ticker"], "name": s["name"], "reason": s["industry"] or "미국 대형주"} for s in market["US"]]
    lists = [
        {"key": "signal", "weight_pct": POSITION_WEIGHT * 100, "evidence": None, "items": signals(book, today)},
        {"key": "reports", "weight_pct": 100 / SLOTS, "evidence": evidence(tests, "REPORTS"), "items": leaders(reported(today), known, today)},
        {"key": "us", "weight_pct": 100 / SLOTS, "evidence": evidence(tests, "US"), "items": leaders(us, known, today)},
    ]
    held = {(p["market"], p["ticker"]) for p in book["positions"]}
    for group in lists:
        for row in group["items"]:
            share = row["market"], row["ticker"]
            row["name"], row["held"] = korean.get(share, row["name"]), share in held
    return {"schema_version": "1.0", "as_of": book["as_of"], "strengths_as_of": market["as_of"],
            "usdkrw": round(float(dollar.iloc[-1]), 2), "stop_pct": STOP * 100, "lists": lists}


def main() -> int:
    ideas = build()
    idea_record.keep(ideas, dt.datetime.now(dt.timezone.utc))
    record = idea_record.score(idea_record.logs())
    for group in ideas["lists"]:
        group["record"] = record.get(group["key"])
    replace_atomic(lake.GOLD_IDEAS, lambda fh: json.dump(ideas, fh, ensure_ascii=False, indent=1, allow_nan=False))
    print(f"ideas as of {ideas['as_of']}: " + ", ".join(f"{g['key']} {len(g['items'])}" for g in ideas["lists"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
