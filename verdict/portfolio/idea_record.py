"""What the strategy decided each evening, and how the shares it chose have really done since they were first published.

An evening's decisions and shares are kept in data/gold/portfolio/ideas/{as_of}.json, written once and never changed, with
the instant they were recorded; portfolio/ideas.py goes on from them. A pick starts the first time a share is listed. It
is bought at the first open after that instant (never one that had already passed) and sold at the first open after the day
no part of the money wants it any more. While it is held, being listed again changes nothing. Costs are taken both ways.
Each pick is compared with its own market's index over the same days. The index is kept at the close only, so at an open it
stands at the close before.

Records until 2026-12-24 are of the rule before this one (`steady`, never in shares) and of lists that are no longer published.
"""
from __future__ import annotations

import datetime as dt
import json

import pandas as pd

from verdict import lake
from verdict.prices.calendars import market_open

LIST, BEFORE = "dual", "steady"  # the strategy's name in the records, and that of the one it took over from
COST = 0.003          # each way, as the share counts assume
INDEX = {"KR": "IDX_KOSPI", "US": "IDX_US"}


def keep(ideas: dict, parts: list[dict], now: dt.datetime) -> None:
    """Record today's decisions and shares, unless this close has been recorded before or a decision is still to come: a later
    run on the same close could not add it."""
    path = lake.GOLD_IDEAS_LOG / f"{ideas['as_of']}.json"
    if path.exists() or ideas["trend"]["next"] <= ideas["as_of"]:
        return
    wanted = {share for part in parts for share in part["shares"]}
    chosen = [{k: i[k] for k in ("market", "ticker", "name", "price", "reason")} for i in ideas["items"] if f"{i['market']}_{i['ticker']}" in wanted]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"as_of": ideas["as_of"], "recorded_at": now.isoformat(timespec="seconds"), "decided": {LIST: parts}, "lists": {LIST: chosen}},
                               ensure_ascii=False, indent=1), encoding="utf-8")


def logs() -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(lake.GOLD_IDEAS_LOG.glob("*.json"))]


def decided(records: list[dict], until: str) -> dict[int, dict]:
    """The newest decision of each part of the money, recorded by `until`."""
    return {part["after"]: part for record in records if record["as_of"] <= until for part in record.get("decided", {}).get(LIST, [])}


def taken_over(records: list[dict]) -> dict[int, dict]:
    """What the rule before this one decided last: what a follower holds until this one's first evening. Without a day, so that
    it is never taken for a decision of this one."""
    last = [record["decided"][BEFORE] for record in records if BEFORE in record.get("decided", {})]
    return {part["after"]: {**part, "day": ""} for part in last[-1]} if last else {}


def _bars(name: str) -> pd.DataFrame | None:
    path = lake.SILVER_PRICES / f"{name}.csv"
    if not path.exists():
        return None
    bars = pd.read_csv(path, index_col=0, parse_dates=True).sort_index()
    return bars[~bars.index.duplicated(keep="last") & (bars["close"] > 0)]


def follow(share: dict, recorded_at: dt.datetime, bars: pd.DataFrame, index: pd.DataFrame, left: dt.datetime | None = None) -> dict:
    """One pick from its first possible open to its sale or the last close. left: when a list first went without it."""
    market = share["market"]
    pick = {**{k: share[k] for k in ("market", "ticker", "name")}, "listed": recorded_at.date().isoformat(), "status": "waiting",
            "entry_date": None, "exit_date": None, "return_pct": None, "index_pct": None}

    def opens(after: dt.datetime) -> pd.DataFrame:
        later = bars[bars.index >= pd.Timestamp(after.date()) - pd.Timedelta(days=1)]
        later = later[[market_open(day.date(), market) > after for day in later.index]]
        return later[later["open"] > 0]
    held = opens(recorded_at)
    if held.empty:
        return pick
    start, paid = held.index[0], float(held["open"].iloc[0])
    after = bars.loc[start:]
    sales = after.iloc[:0] if left is None else opens(left)
    sales = sales[sales.index > start]
    sold = not sales.empty
    end, price = (sales.index[0], float(sales["open"].iloc[0])) if sold else (after.index[-1], float(after["close"].iloc[-1]))
    closes = index["close"]
    base, level = closes[closes.index < start], closes[closes.index < end] if sold else closes[closes.index <= end]
    change = None if base.empty or level.empty else round((float(level.iloc[-1]) / float(base.iloc[-1]) - 1) * 100, 2)
    gross = price / paid * (1 - COST) ** (2 if sold else 1)
    return {**pick, "status": "sold" if sold else "held", "entry_date": f"{start:%Y-%m-%d}", "exit_date": f"{end:%Y-%m-%d}" if sold else None,
            "return_pct": round((gross - 1) * 100, 2), "index_pct": change}


def score(records: list[dict]) -> dict:
    index = {market: _bars(name) for market, name in INDEX.items()}
    picks: list[dict] = []
    open_until: dict[tuple[str, str], str | None] = {}  # exit date of the last pick; None while it is held
    own = [r for r in records if LIST in r["lists"]]
    for at, record in enumerate(own):
        for share in record["lists"][LIST]:
            code = share["market"], share["ticker"]
            if code in open_until and (open_until[code] is None or record["as_of"] < open_until[code]):
                continue
            bars = _bars("_".join(code))
            if bars is None or index[share["market"]] is None:
                continue
            left = next((dt.datetime.fromisoformat(r["recorded_at"]) for r in own[at + 1:] if code not in {(s["market"], s["ticker"]) for s in r["lists"][LIST]}), None)
            pick = follow(share, dt.datetime.fromisoformat(record["recorded_at"]), bars, index[share["market"]], left)
            open_until[code] = pick["exit_date"]
            picks.append(pick)
    done = [p for p in picks if p["return_pct"] is not None and p["index_pct"] is not None]
    mean = lambda name: round(sum(p[name] for p in done) / len(done), 2) if done else None  # noqa: E731
    return {"since": own[0]["as_of"] if own else None, "scored": len(done), "avg_return_pct": mean("return_pct"), "avg_index_pct": mean("index_pct"),
            "beat": sum(p["return_pct"] > p["index_pct"] for p in done), "picks": picks[::-1]}
