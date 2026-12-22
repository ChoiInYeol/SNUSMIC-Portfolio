"""How the recommended lists of build_ideas.py have really done since they were first published.

Every refresh keeps that day's lists in data/gold/portfolio/ideas/{as_of}.json, written once and never changed,
with the instant they were recorded. A pick starts the first time a share appears on a list. It is bought at the
first open after that instant (never one that had already passed), and sold as the list says: at the open after a
close 8% under the price paid, or under its 50-day average. While it is held, appearing again changes nothing.
Costs are taken both ways. Each pick is compared with its own market's index over the same days. The index is
kept at the close only, so at an open it stands at the close before.
"""
from __future__ import annotations

import datetime as dt
import json

import pandas as pd

import lake
from backtest.parking_engine import market_open
from backtest.slots import STOP

LISTS = ("reports",)  # scored here; the signals have their own record (build_forward_record.py)
LOGGED = (*LISTS, "KOSPI200", "KOSDAQ150")  # the monthly index lists are kept, to be scored once months have passed
COST = 0.003          # each way, as the share counts assume
INDEX = {"KR": "IDX_KOSPI", "US": "IDX_US"}


def keep(ideas: dict, now: dt.datetime) -> None:
    """Record today's lists unless this close has been recorded before."""
    path = lake.GOLD_IDEAS_LOG / f"{ideas['as_of']}.json"
    if path.exists():
        return
    lists = {g["key"]: [{k: i[k] for k in ("market", "ticker", "name", "price")} for i in g["items"]]
             for g in ideas["lists"] if g["key"] in LOGGED}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"as_of": ideas["as_of"], "recorded_at": now.isoformat(timespec="seconds"), "lists": lists},
                               ensure_ascii=False, indent=1), encoding="utf-8")


def logs() -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(lake.GOLD_IDEAS_LOG.glob("*.json"))]


def _bars(name: str) -> pd.DataFrame | None:
    path = lake.SILVER_PRICES / f"{name}.csv"
    if not path.exists():
        return None
    bars = pd.read_csv(path, index_col=0, parse_dates=True).sort_index()
    return bars[~bars.index.duplicated(keep="last") & (bars["close"] > 0)]


def follow(share: dict, recorded_at: dt.datetime, bars: pd.DataFrame, index: pd.DataFrame) -> dict:
    """One pick from its first possible open to its sale or the last close."""
    market = share["market"]
    pick = {**{k: share[k] for k in ("market", "ticker", "name")}, "listed": recorded_at.date().isoformat(), "status": "waiting",
            "entry_date": None, "exit_date": None, "return_pct": None, "index_pct": None}
    later = bars[bars.index >= pd.Timestamp(recorded_at.date()) - pd.Timedelta(days=1)]
    held = later[[market_open(day.date(), market) > recorded_at for day in later.index]]
    held = held[held["open"] > 0]
    if held.empty:
        return pick
    start, paid = held.index[0], float(held["open"].iloc[0])
    trend = bars["close"].rolling(50).mean()
    after = bars.loc[start:]
    broken = after.index[(after["close"] < paid * (1 - STOP)) | (after["close"] < trend.loc[start:])]
    sales = after[(after.index > broken[0]) & (after["open"] > 0)] if len(broken) else after.iloc[:0]
    sold = not sales.empty
    end, price = (sales.index[0], float(sales["open"].iloc[0])) if sold else (after.index[-1], float(after["close"].iloc[-1]))
    closes = index["close"]
    base, level = closes[closes.index < start], closes[closes.index < end] if sold else closes[closes.index <= end]
    change = None if base.empty or level.empty else round((float(level.iloc[-1]) / float(base.iloc[-1]) - 1) * 100, 2)
    gross = price / paid * (1 - COST) ** (2 if sold else 1)
    return {**pick, "status": "sold" if sold else "held", "entry_date": f"{start:%Y-%m-%d}", "exit_date": f"{end:%Y-%m-%d}" if sold else None,
            "return_pct": round((gross - 1) * 100, 2), "index_pct": change}


def score(records: list[dict]) -> dict[str, dict]:
    index = {market: _bars(name) for market, name in INDEX.items()}
    out = {}
    for key in LISTS:
        picks: list[dict] = []
        open_until: dict[tuple[str, str], str | None] = {}  # exit date of the last pick; None while it is held
        for record in records:
            for share in record["lists"].get(key, ()):
                code = share["market"], share["ticker"]
                if code in open_until and (open_until[code] is None or record["as_of"] < open_until[code]):
                    continue
                bars = _bars("_".join(code))
                if bars is None or index[share["market"]] is None:
                    continue
                pick = follow(share, dt.datetime.fromisoformat(record["recorded_at"]), bars, index[share["market"]])
                open_until[code] = pick["exit_date"]
                picks.append(pick)
        done = [p for p in picks if p["return_pct"] is not None and p["index_pct"] is not None]
        mean = lambda name: round(sum(p[name] for p in done) / len(done), 2) if done else None  # noqa: E731
        out[key] = {"since": records[0]["as_of"] if records else None, "scored": len(done), "waiting": sum(p["status"] == "waiting" for p in picks),
                    "avg_return_pct": mean("return_pct"), "avg_index_pct": mean("index_pct"),
                    "beat": sum(p["return_pct"] > p["index_pct"] for p in done), "picks": picks[::-1]}
    return out
