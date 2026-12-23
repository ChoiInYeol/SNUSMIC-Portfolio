"""Write data/gold/portfolio/ideas.json: what a reader could buy at the next open, with prices to size it by.

Lists, each with its own sizing (share of the money given to that method):

- signal   the adopted strategy's pending buys: a club's buy report enters at the next open, at 5% of the account,
           with the chandelier stop of the last close.
- steady   strategies/steady-reports.toml as decided at the last month end (factory/live.py): the strongest report shares
           at 5% each while the KOSPI is above its average, the all-weather funds for the rest of the money. No stop.
           While funds are held, `waiting` names the shares that would be bought if the index were up today.
           `decision` says what to sell and buy, on the evening the month is decided and only then.

- KOSPI200, KOSDAQ150   the monthly rule of index_trend.py as decided at the last month end: the strongest members at
           5% each while the index trends up, the all-weather funds otherwise. No stop: it is decided once a month.

All but the first ignore the signals. Each beat its index in the backtest, which travels with the list as its evidence
with whether the gap is sure (`proven`: the 95% interval lies above 0).
The slot rule that chose from the reports before (`reports`: trend template, RS of 70 or more, ten slots) is no longer
shown as a list. It is still worked out each day, so that its record goes on beside the new one's (`compared`).
There is no list of large US shares: that rule was tested only on today's large companies, which flatters it.
Prices are the pipeline's own (never Naver's). The market's strengths come from the last naver-stock load
(data/gold/market/strengths.json); trend and strength are worked out again on today's prices.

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
from backtest.warehouse import load_kospi, load_prices
from factory import live, spec
from lake_prices import replace_atomic
from market_calendars import month_end, month_ended
from strategy_catalog import PARKED

SLOTS = 10
STALE_DAYS = 7  # a share whose last bar is older is halted or delisted
STEADY = "steady-reports"  # the strategy file the list `steady` follows
WAITING = 10
PRICED = 0.8  # a month is decided once this part of the Korean report shares has that day's bar
CHANDELIER = lake.ROOT / "scripts" / "backtest" / "chandelier_params.json"
INDEX_AVERAGE = 200  # index_trend.AVERAGE, which reads the private database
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
    rs = ranked(power, known)
    return (float(power), rs) if rs >= RS_FLOOR else None


def ranked(power: float, known: np.ndarray) -> int:
    return min(int(1 + round(98 * np.searchsorted(known, power) / max(len(known) - 1, 1))), 99)


def item(market: str, ticker: str, name: str, bars: pd.DataFrame, stop: float | None, reason: str, weight: float, **more: object) -> dict:
    price = float(bars["close"].iloc[-1])
    return {"market": market, "ticker": ticker, "name": name, "price": round(price, 4), "quote_date": f"{bars.index[-1]:%Y-%m-%d}",
            "stop": None if stop is None else round(stop, 4), "reason": reason, "weight_pct": round(100 * weight, 2), **more}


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
                        f"{clubs} 매수 리포트 {buy['trigger_reports'][0]['report_date'].replace('-', '.')}", POSITION_WEIGHT, rs=None))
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
                                      bars["close"].iloc[-1] * (1 - STOP), share["reason"], 1 / SLOTS, rs=rs)))
    return [row for _, row in sorted(found, key=lambda pair: -pair[0])[:SLOTS]]


def reported(today: dt.date) -> list[dict]:
    table = pd.read_csv(lake.GOLD_REPORT_PERFORMANCE, encoding="utf-8-sig", dtype={"ticker": str})
    since = (pd.Timestamp(today) - pd.DateOffset(months=REPORT_MONTHS)).strftime("%Y-%m-%d")
    table = table[(table["rating_class"] == "buy") & (table["report_date"] >= since) & table["market"].isin(["KR", "US"])]
    latest = table.sort_values("report_date").drop_duplicates(["market", "ticker"], keep="last")
    return [{"market": r.market, "ticker": r.ticker, "name": r.display_name,
             "reason": f"{SCHOOLS.get(r.school, r.school)} 매수 리포트 {r.report_date.replace('-', '.')}"} for r in latest.itertuples()]


def priced(day: dt.date, today: dt.date, pool: list[dict]) -> bool:
    """Whether the close of `day` is in: the index has it, and so do nearly all Korean shares that still trade."""
    last = [bars.index[-1].date() for r in pool if r["market"] == "KR" and (bars := quote("KR", r["ticker"], today)) is not None]
    return pd.Timestamp(day) in load_kospi().index and bool(last) and sum(d >= day for d in last) >= PRICED * len(last)


def decision(before: dict | None, now: dict, names: dict[str, str], size: float) -> list[str]:
    """What the month's decision changes, in words for the site and the message."""
    if before is None:
        return []
    listed = lambda shares: ", ".join(names.get(s, s.split("_", 1)[1]) for s in shares)  # noqa: E731
    sold, bought = [s for s in before["shares"] if s not in now["shares"]], [s for s in now["shares"] if s not in before["shares"]]
    rest = round(100 * (1 - size * len(now["shares"])))
    if not now["shares"]:
        return [f"주식을 모두 팔고 올웨더로 옮깁니다. 팔 종목: {listed(sold)}"] if sold else ["변경 없음. 올웨더를 계속 보유합니다."]
    out = [f"올웨더를 {f'{rest}%로 줄이고' if rest else '모두 팔고'} 주식 {len(bought)}종목을 삽니다."] if not before["shares"] else []
    out += [f"팔 종목: {listed(sold)}"] if sold else []
    out += [f"새로 살 종목: {listed(bought)}"] if bought else []
    kept = len(now["shares"]) - len(bought)
    return out + ([f"계속 보유하는 {kept}종목은 {100 * size:g}%로 다시 맞춥니다."] if kept else [])


def steady(plan: spec.Plan, today: dt.date, records: list[dict], pool: list[dict]) -> dict:
    """What the month's decision was. Once recorded it is not worked out again: a report or a price corrected later must
    not change what was already bought. Until that day's closes are in, the decision before it stands."""
    day = month_ended(today)
    known = [r["decided"]["steady"] for r in records if r["as_of"] <= today.isoformat() and "steady" in r.get("decided", {})]
    if known and known[-1]["day"] == day.isoformat():
        return known[-1]
    if known and not priced(day, today, pool):
        print(f"::warning::the closes of {day} are not in yet; the decision of {known[-1]['day']} stands")
        return known[-1]
    found = live.decide(plan, live.recent(pd.Timestamp(day)), set(known[-1]["shares"]) if known else set())
    return {"day": day.isoformat(), "up": found.up, "shares": list(found.shares)}


def report_items(shares: list[str], pool: dict[str, dict], known: dict[str, np.ndarray], weight: float, today: dt.date) -> list[dict]:
    out = []
    for share in shares:
        market, ticker = share.split("_", 1)
        bars, own = quote(market, ticker, today), pool.get(share, {"name": ticker, "reason": ""})
        if bars is None:
            print(f"::warning::{share} has no recent price and is left out of the list")
            continue
        power = strength(bars["close"].to_frame("x"))["x"].iloc[-1]
        out.append(item(market, ticker, own["name"], bars, None, own["reason"], weight, rs=ranked(power, known[market]) if np.isfinite(power) else None))
    return out


def funds(parked: dict[str, float], part: float, today: dt.date) -> list[dict]:
    """The all-weather funds with `part` of the money."""
    return _priced([("US", ticker, ticker, f"{PARKED[ticker]}, 비중 {round(100 * weight * part, 1):g}%", weight * part, None) for ticker, weight in parked.items()], today) if part > 1e-9 else []


def index_items(state: dict, trend: dict, industries: dict[str, str | None], today: dt.date) -> list[dict]:
    """The month's shares while the index trends up, else the parked funds."""
    if not state["up"]:
        return funds(trend["parked"], 1.0, today)
    return _priced([("KR", s["ticker"], s["name"], industries.get(s["ticker"]) or "", 1 / trend["held"], s["rs"]) for s in state["shares"]], today)


def _priced(rows: list[tuple], today: dt.date) -> list[dict]:
    out = []
    for market, ticker, name, reason, weight, rs in rows:
        bars = quote(market, ticker, today)
        if bars is None:
            print(f"::warning::{ticker} has no recent price and is left out of the list")
            continue
        out.append(item(market, ticker, name, bars, None, reason, weight, rs=rs))
    return out


def index_evidence(test: dict) -> dict:
    rows = {r["key"]: r for r in test["rows"]}
    rule, index = rows["rule"], rows["index"]
    return {"start": test["start"], "end": test["end"], "cagr_pct": round(rule["cagr"], 1), "mdd_pct": round(rule["mdd"], 1),
            "index_cagr_pct": round(index["cagr"], 1), "index_mdd_pct": round(index["mdd"], 1), "low": round(rule["low"], 1), "high": round(rule["high"], 1), "made": None}


def file_evidence(found: dict) -> dict:
    """The strategy file as it stands, over all its days. `made` says from when on its results are news."""
    row = next(r for r in found["strategies"] if r["key"] == STEADY)
    whole = row["base"]["all"]
    return {"start": row["start"], "end": row["end"], **{f"{k}_pct": round(whole[k], 1) for k in ("cagr", "mdd", "index_cagr", "index_mdd")},
            "low": round(whole["gap"] - whole["error"], 1), "high": round(whole["gap"] + whole["error"], 1), "made": row["made"]}


def build(records: list[dict]) -> tuple[dict, dict]:
    """The lists for the reader, and what idea_record.py keeps of the day."""
    book, market, tests = _json(lake.GOLD_SOTA_PORTFOLIO), _json(lake.GOLD_MARKET_STRENGTHS), _json(lake.GOLD_MARKET_TESTS)
    today = dt.date.fromisoformat(book["as_of"])
    trend, rated = _json(lake.GOLD_INDEX_TREND), _json(lake.GOLD_MARKET_RS)["stocks"]
    korean = {(s["market"], s["ticker"]): s["name"] for s in rated if s["market"] == "KR"}
    industries = {s["ticker"]: s["industry"] for s in rated if s["market"] == "KR"}
    known = {name: np.array(values) for name, values in market["strengths"].items()}
    dollar = pd.read_csv(lake.SILVER_PRICES / "IDX_USDKRW.csv", index_col=0, parse_dates=True)["close"].dropna()
    dollar = dollar[: pd.Timestamp(today)]
    plan, reports = spec.load(STEADY).plan(), reported(today)
    pool = {f"{r['market']}_{r['ticker']}": {**r, "name": korean.get((r["market"], r["ticker"]), r["name"])} for r in reports}
    decided, now = steady(plan, today, records, reports), live.decide(plan, live.recent(pd.Timestamp(today)))
    chosen = report_items(decided["shares"], pool, known, plan.size, today)
    earlier = [r for r in records if r["as_of"] < today.isoformat() and "steady" in r.get("decided", {})]
    names = {f"{s['market']}_{s['ticker']}": s["name"] for r in earlier for s in r["lists"]["steady"]} | {key: r["name"] for key, r in pool.items()}
    due = month_end(today) if decided["day"] == month_ended(today).isoformat() else month_ended(today)  # still to be decided
    fresh = bool(earlier) and earlier[-1]["decided"]["steady"]["day"] != decided["day"]
    lists = [
        {"key": "steady", "decision": decision(earlier[-1]["decided"]["steady"], decided, names, plan.size) if fresh else [], "trend": {"up": decided["up"], "decided": decided["day"], "next": due.isoformat(), "gap": round(now.gap, 1), "as_of": today.isoformat(), "average": live.average(plan)},
         "evidence": file_evidence(_json(lake.GOLD_FACTORY)), "items": chosen + funds(trend["parked"], 1 - plan.size * len(chosen), today),
         "waiting": [] if decided["up"] else report_items(list(now.ranked[:WAITING]), pool, known, plan.size, today)},
        *({"key": index, "trend": {**{k: state[k] for k in ("up", "decided", "next", "gap", "as_of")}, "average": INDEX_AVERAGE},
           "evidence": index_evidence(tests["index_trend"][index]), "waiting": [], "items": index_items(state, trend, industries, today)}
          for index, state in trend["indexes"].items()),
        {"key": "signal", "trend": None, "evidence": None, "waiting": [], "items": signals(book, today)},
    ]
    before = leaders(reports, known, today)
    held = {(p["market"], p["ticker"]) for p in book["positions"]}
    for group in lists:
        for row in (*group["items"], *group["waiting"]):
            share = row["market"], row["ticker"]
            row["name"], row["held"] = korean.get(share, row["name"]), share in held
    ideas = {"schema_version": "1.0", "as_of": book["as_of"], "strengths_as_of": market["as_of"],
             "usdkrw": round(float(dollar.iloc[-1]), 2), "stop_pct": STOP * 100, "lists": lists}
    named = [{"market": share.split("_", 1)[0], "ticker": share.split("_", 1)[1], "name": pool.get(share, {}).get("name", share.split("_", 1)[1])} for share in decided["shares"]]
    kept = {"steady": named, "reports": before, **{g["key"]: g["items"] for g in lists if g["key"] in trend["indexes"]}}
    return ideas, {"as_of": book["as_of"], "decided": {"steady": decided}, "lists": kept}


def main() -> int:
    ideas, day = build(idea_record.logs())
    idea_record.keep(day, dt.datetime.now(dt.timezone.utc))
    record = idea_record.score(idea_record.logs())
    for group in ideas["lists"]:
        group["record"] = record.get(group["key"])
    ideas["compared"] = [{"key": "reports", "record": record["reports"]}]
    replace_atomic(lake.GOLD_IDEAS, lambda fh: json.dump(ideas, fh, ensure_ascii=False, indent=1, allow_nan=False))
    print(f"ideas as of {ideas['as_of']}: " + ", ".join(f"{g['key']} {len(g['items'])}" for g in ideas["lists"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
