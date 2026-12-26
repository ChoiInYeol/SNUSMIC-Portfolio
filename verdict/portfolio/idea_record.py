"""What each followed strategy decided, and how the shares it chose have really done since they were first published.

An evening's decisions and shares are kept in data/gold/portfolio/ideas/, one folder for a strategy (factory/followed.py), as
{as_of}.json, written once and never changed, with the instant they were told; portfolio/ideas.py goes on from them. What a later
run decides on the same close, because a source came late, is a file of its own ({as_of}_2.json). A pick starts the first time a
share is listed. It is bought at the first open after that instant (never one that had already passed) and sold at the first open
after the day no part of the money wants it any more. While it is held, being listed again changes nothing. Beside each pick stands
the same money in a fund of its index, bought and sold at the same opens. Both are counted in won, the pick after costs.

Dual momentum's records until 2026-12-24 are of the rule before it (`steady`, never in shares) and of lists that are no longer published.
"""
from __future__ import annotations

import datetime as dt
import itertools
import json
from collections.abc import Iterator
from zoneinfo import ZoneInfo

import pandas as pd

from verdict import lake
from verdict.backtest import costs
from verdict.factory.followed import DUAL, Followed
from verdict.prices.calendars import first_open, market_close, market_open
from verdict.prices.indices import index_fund, load_usdkrw

BEFORE = "steady"     # the rule that dual momentum took over from
KST = ZoneInfo("Asia/Seoul")


def keep(one: Followed, ideas: dict, parts: list[dict], now: dt.datetime) -> None:
    """Record what stands this evening, unless a part of the money has never been decided, or the last record is of a later close or says
    the same of this one."""
    if not all(part["day"] for part in parts):
        return
    if (last := logs(one)[-1:]) and (last[0]["as_of"] > ideas["as_of"] or (last[0]["as_of"], [*last[0]["parts"].values()]) == (ideas["as_of"], parts)):
        return
    wanted = {share for part in parts for share in part["shares"]}
    chosen = [{k: i[k] for k in ("market", "ticker", "name", "price", "reason")} for i in ideas["items"] if f"{i['market']}_{i['ticker']}" in wanted]
    path = next(path for n in itertools.count(1) if not (path := one.log / f"{ideas['as_of']}{f'_{n}' if n > 1 else ''}.json").exists())
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"as_of": ideas["as_of"], "recorded_at": now.isoformat(timespec="seconds"), "decided": {one.key: parts}, "lists": {one.key: chosen}},
                               ensure_ascii=False, indent=1), encoding="utf-8")


def logs(one: Followed) -> list[dict]:
    """Every evening on which a strategy was recorded: the close, the instant, the standing decision of each part of its money, its shares."""
    kept = (json.loads(path.read_text(encoding="utf-8")) for path in sorted(one.log.glob("*.json")))
    return [{"as_of": r["as_of"], "recorded_at": r["recorded_at"], "parts": {part["after"]: part for part in r["decided"][one.key]}, "shares": r["lists"][one.key]}
            for r in kept if one.key in r.get("decided", {})]


def decided(records: list[dict], until: str = "9999") -> dict[int, dict]:
    """The newest decision of each part of the money, on a close up to `until`."""
    return {after: part for record in records if record["as_of"] <= until for after, part in record["parts"].items()}


def standing(one: Followed, records: list[dict]) -> Iterator[tuple[dict, set[str]]]:
    """Each record with the decision of every part of the money that stands after it, and what these hold: the shares, and "" for the
    funds while a part has room for them. From the first on after which all parts are known."""
    state: dict[int, dict] = {}
    for record in records:
        state = state | record["parts"]
        if len(state) == len(one.plan.after):
            room = one.plan.parked == "allweather" and any(len(part["shares"]) < one.plan.hold for part in state.values())
            yield {**record, "parts": state}, {share for part in state.values() for share in part["shares"]} | ({""} if room else set())


def instant(record: dict) -> dt.datetime:
    """When it was told. One of the time before the strategy was published knew the closes of both countries: it was traded at the next open."""
    return dt.datetime.fromisoformat(record["recorded_at"]) if "recorded_at" in record else dt.datetime.combine(dt.date.fromisoformat(record["as_of"]), dt.time(23), dt.timezone.utc)


def told(records: list[dict], parts: list[dict]) -> dt.datetime | None:
    """When what stands now was first told; None while no record says it."""
    days = {part["after"]: part["day"] for part in parts}
    return next((instant(r) for r in records if {after: part["day"] for after, part in r["parts"].items()} == days), None)


def traded(records: list[dict], market: str, now: dt.datetime) -> dict[int, dict]:
    """The decisions that a follower has traded in this market: those whose first open after they were told is behind us, with its whole session."""
    return decided([r for r in records if market_close(first_open(instant(r), market), market) <= now])


def taken_over(one: Followed) -> dict[int, dict]:
    """What the rule before dual momentum decided last: what a follower holds until its first evening. Without a day, so that it is
    never taken for a decision of this one."""
    kept = [json.loads(path.read_text(encoding="utf-8")) for path in sorted(one.log.glob("*.json"))] if one == DUAL else []
    last = [record["decided"][BEFORE] for record in kept if BEFORE in record.get("decided", {})]
    return {part["after"]: {**part, "day": ""} for part in last[-1]} if last else {}


def bars_of(name: str) -> pd.DataFrame | None:
    path = lake.SILVER_PRICES / f"{name}.csv"
    if not path.exists():
        return None
    bars = pd.read_csv(path, index_col=0, parse_dates=True).sort_index()
    return bars[~bars.index.duplicated(keep="last") & (bars["close"] > 0)]


def in_won(bars: pd.DataFrame, market: str) -> pd.DataFrame:
    """Opens and closes in won. An American open takes the dollar of the day before, as in every backtest."""
    bars = bars.reindex(columns=["open", "close"])  # a fund whose opens could not be had yet has none to buy at
    if market == "KR":
        return bars
    dollar = load_usdkrw().dropna()
    dollar = dollar.reindex(dollar.index.union(bars.index)).ffill()
    return pd.DataFrame({"open": bars["open"] * dollar.shift()[bars.index], "close": bars["close"] * dollar[bars.index]})


def funds(one: Followed) -> dict[str, pd.DataFrame]:
    """For the shares of each country, the fund of the index they are compared with, in won."""
    return {market: in_won(index_fund(index), market) for market, index in one.index.items()}


def trade(bars: pd.DataFrame, market: str, after: dt.datetime, left: dt.datetime | None = None) -> tuple[pd.Timestamp, pd.Timestamp | None, float] | None:
    """Bought at the first open after an instant, and sold at the first one after another or still there at the last close: both days
    and what 1 has become, before costs. None while there has been no open to buy at."""
    def opens(instant: dt.datetime, since: pd.Timestamp) -> pd.Timestamp | None:
        return next((day for day in bars.index[(bars.index >= since) & (bars["open"] > 0)] if market_open(day.date(), market) > instant), None)
    start = opens(after, pd.Timestamp(after.date()) - pd.Timedelta(days=1))
    if start is None:
        return None
    end = None if left is None else opens(left, max(start, pd.Timestamp(left.date()) - pd.Timedelta(days=2)) + pd.Timedelta(days=1))
    return start, end, float((bars["close"].iloc[-1] if end is None else bars["open"][end]) / bars["open"][start])


def gain(worth: float) -> float:
    """In %, after what buying costs."""
    return round(100 * (worth * (1 - costs.BASE.buy) - 1), 2)


def picks(one: Followed, records: list[dict]) -> list[dict]:
    """How every share a strategy listed has done, in the order it was asked for. `day`: the close that did; `price`: what it opened at
    when it was bought, in its own currency; `last`: what it was sold at, or its last close; `index`: whose fund it is compared with."""
    fund = funds(one) if any(record["shares"] for record in records) else {}
    out: list[dict] = []
    open_until: dict[tuple[str, str], str | None] = {}  # exit date of the last pick; None while it is held
    for at, record in enumerate(records):
        for share in record["shares"]:
            code = share["market"], share["ticker"]
            if code in open_until and (open_until[code] is None or record["as_of"] < open_until[code]):
                continue
            if (bars := bars_of("_".join(code))) is None:
                continue
            left = next((instant(r) for r in records[at + 1:] if code not in {(s["market"], s["ticker"]) for s in r["shares"]}), None)
            pick = {**{k: share[k] for k in ("market", "ticker", "name")}, "day": record["as_of"], "status": "waiting", "entry_date": None, "price": None, "exit_date": None, "last": None,
                    "return_pct": None, "index": one.index[code[0]], "index_pct": None}
            if own := trade(in_won(bars, code[0]), code[0], instant(record), left):
                start, end, worth = own
                index = trade(fund[code[0]], code[0], instant(record), end and left)
                pick |= {"status": "sold" if end else "held", "entry_date": f"{start:%Y-%m-%d}", "price": round(float(bars["open"][start]), 4), "exit_date": end and f"{end:%Y-%m-%d}",
                         "last": round(float(bars["open"][end] if end else bars["close"].iloc[-1]), 4),
                         "return_pct": gain(worth * (1 - costs.BASE.sell if end else 1)), "index_pct": index and round(100 * (index[2] - 1), 2)}
            open_until[code] = pick["exit_date"]
            out.append(pick)
    return out


def averages(found: list[dict]) -> dict:
    """How many of these picks have been bought and can be compared, and what they have made on average, beside their funds."""
    done = [p for p in found if p["return_pct"] is not None and p["index_pct"] is not None]
    return {"scored": len(done), **{f"avg_{name}": round(sum(p[name] for p in done) / len(done), 2) if done else None for name in ("return_pct", "index_pct")}}


def score(one: Followed, records: list[dict]) -> dict:
    """The picks, newest first, and what they come to."""
    found = picks(one, records)
    return {"since": records[0]["as_of"] if records else None, **averages(found),
            "beat": sum(p["return_pct"] > p["index_pct"] for p in found if p["return_pct"] is not None and p["index_pct"] is not None), "picks": found[::-1]}
