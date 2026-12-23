"""Write data/gold/portfolio/ideas.json: what a reader could buy at the next open, with prices to size it by.

Lists, each with its own sizing (share of the money given to that method):

- steady     strategies/steady-reports.toml: the strongest report shares while the KOSPI is above its average, the
             all-weather funds for the rest of the money. A quarter of the money is decided at each month end and 5, 10
             and 15 sessions later (factory/live.py), so the list is the sum of four decisions.
- KOSPI200   strategies/kospi200-dual.toml: the same rule on the members of the index. It needs the private database and is
             decided when that is published (market.index_trend.follow).
             On both, `waiting` names what would be bought if the index were up today, and `decision` says what to sell
             and buy on the evening a part is decided and only then. No stop.
- KOSDAQ150  the monthly rule of market/index_trend.py as decided at the last month end.
- signal     the adopted strategy's pending buys: a club's buy report enters at the next open, at 5% of the account,
             with the chandelier stop of the last close.

The backtest travels with each list as its evidence. `track` is what the whole of `steady` has earned since it was first
published, beside its yardsticks (factory/track.py).
The slot rule that chose from the reports before (`reports`: trend template, RS of 70 or more, ten slots) is no longer
shown as a list. It is still worked out each day, so that its record goes on beside the new one's (`compared`).
There is no list of large US shares: that rule was tested only on today's large companies, which flatters it.
Prices are the pipeline's own (never Naver's). The market's strengths come from the last naver-stock load
(data/gold/market/strengths.json); trend and strength are worked out again on today's prices when they are newer.

    uv run python -m verdict.portfolio.ideas
"""
from __future__ import annotations

import datetime as dt
import json
import sys

import numpy as np
import pandas as pd

from verdict import lake
from verdict.backtest import allweather
from verdict.backtest.chandelier import CHANDELIER_PARAMS_PATH
from verdict.backtest.config import POSITION_WEIGHT
from verdict.backtest.frames import load_prices
from verdict.backtest.slots import STOP
from verdict.backtest.trend import REPORT_MONTHS, RS_FLOOR, YEAR, strength, template
from verdict.factory import live, spec, track
from verdict.files import replace_atomic
from verdict.portfolio import idea_record
from verdict.prices.calendars import month_end, month_ended, previous_trading_day
from verdict.prices.indices import load_kosdaq, load_kospi, load_nasdaq100, load_sp500, load_usdkrw
from verdict.site.catalog import CLUBS, PARKED

SLOTS = 10
STALE_DAYS = 7  # a share whose last bar is older is halted or delisted
STEADY, KOSPI200 = "steady-reports", "kospi200-dual"  # the strategy files the lists `steady` and `KOSPI200` follow
WAITING = 10
INDICES = {"KOSPI": load_kospi, "KOSDAQ": load_kosdaq, "SP500": load_sp500, "NASDAQ100": load_nasdaq100, "USDKRW": load_usdkrw}
PRICED = 0.8  # a month is decided once this part of the Korean report shares has that day's bar
INDEX_AVERAGE = 200  # market.index_trend.AVERAGE, which reads the private database
SCHOOLS = {key: name.split()[-1] for key, name in CLUBS.items()}  # 성균관대 STAR -> STAR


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
    value = (bars["close"] * bars["volume"]).tail(20).median() if "volume" in bars else np.nan
    return {"market": market, "ticker": ticker, "name": name, "price": round(price, 4), "quote_date": f"{bars.index[-1]:%Y-%m-%d}",
            "stop": None if stop is None else round(stop, 4), "reason": reason, "weight_pct": round(100 * weight, 2),
            "traded": None if not value > 0 else float(value), **more}


def signals(book: dict, today: dt.date) -> list[dict]:
    params = _json(CHANDELIER_PARAMS_PATH)["best_params"]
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


def report_items(weights: dict[str, float], pool: dict[str, dict], known: dict[str, np.ndarray], today: dt.date) -> list[dict]:
    out = []
    for share, weight in weights.items():
        market, ticker = share.split("_", 1)
        bars, own = quote(market, ticker, today), pool.get(share, {"name": ticker, "reason": ""})
        if bars is None:
            print(f"::warning::{share} has no recent price and is left out of the list")
            continue
        power = strength(bars["close"].to_frame("x"))["x"].iloc[-1]
        out.append(item(market, ticker, own["name"], bars, None, own["reason"], weight, rs=ranked(power, known[market]) if np.isfinite(power) else None))
    return out


def funds(parked: dict[str, float], part: float, today: dt.date) -> list[dict]:
    """The all-weather funds with `part` of the money, each in the cheaper share of the same index where there is one."""
    rows = []
    for ticker, weight in parked.items() if part > 1e-9 else ():
        smaller = allweather.SMALLER.get(ticker, ticker)
        use = smaller if quote("US", smaller, today) is not None else ticker
        rows.append(("US", use, use, f"{PARKED[ticker]}, 비중 {round(100 * weight * part, 1):g}%", weight * part, None))
    return _priced(rows, today)


def dual(key: str, plan: spec.Plan, parts: list[dict], before: dict[int, dict], gap: float, waiting: list[str], pool: dict[str, dict],
         known: dict[str, np.ndarray], as_of: dt.date, today: dt.date) -> dict:
    """A strategy file's list: each part of the money holds what its own day decided, and the list is their sum."""
    each, weights = 1 / len(parts), {}
    for part in parts:
        for share in part["shares"]:
            weights[share] = weights.get(share, 0.0) + each * plan.size
    items = report_items(dict(sorted(weights.items(), key=lambda w: -w[1])), pool, known, today)
    names = {share: row["name"] for share, row in pool.items()}
    lines = []
    for part in parts:
        last = before.get(part["after"])
        if last and last["day"] != part["day"]:
            lines += [f"자금의 {len(parts)}분의 1을 새로 판단했습니다." if len(parts) > 1 else "", *decision(last, part, names, plan.size)]
    stand = [{"up": p["up"], "next": (month_end(as_of, p["after"]) if p["day"] == month_ended(as_of, p["after"]).isoformat()
                                      else month_ended(as_of, p["after"])).isoformat()} for p in parts]  # the second: still to be decided
    return {"key": key, "decision": [line for line in lines if line], "items": items + funds(allweather.WEIGHTS, 1 - sum(weights.values()), today),
            "trend": {"up": any(p["up"] for p in parts), "next": min(p["next"] for p in stand), "gap": round(gap, 1), "as_of": as_of.isoformat(),
                      "average": live.average(plan), "parts": stand},
            "waiting": [] if all(p["up"] for p in parts) else report_items(dict.fromkeys(waiting, plan.size), pool, known, today)}


def index_items(state: dict, trend: dict, industries: dict[str, str | None], today: dt.date) -> list[dict]:
    """The month's shares while the index trends up, else the parked funds."""
    if not state["up"]:
        return funds(allweather.WEIGHTS, 1.0, today)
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
    return {"start": test["start"], "cagr_pct": round(rule["cagr"], 1), "mdd_pct": round(rule["mdd"], 1),
            "index_cagr_pct": round(index["cagr"], 1), "index_mdd_pct": round(index["mdd"], 1), "low": round(rule["low"], 1), "high": round(rule["high"], 1), "made": None}


def file_evidence(found: dict, key: str) -> dict | None:
    """The strategy file as it stands, over all its days. `made` says from when on its results are news."""
    row = next((r for r in found["strategies"] if r["key"] == key), None)
    if row is None or row.get("digest") != spec.load(key).digest:
        print(f"::warning::{key}.toml has changed since it was tested: no evidence is shown. Run: uv run va factory study {key}")
        return None
    whole = row["base"]["all"]
    return {"start": row["start"], **{f"{k}_pct": round(whole[k], 1) for k in ("cagr", "mdd", "index_cagr", "index_mdd")},
            "low": round(whole["gap"] - whole["error"], 1), "high": round(whole["gap"] + whole["error"], 1), "made": row["made"]}


def _untraded_since(today: dt.date) -> str:
    """The evening up to which decisions have been traded: a newer one stays on the page until Seoul has opened on it, however
    many days off lie between."""
    return (previous_trading_day(today, "KR", inclusive=True) - dt.timedelta(days=1)).isoformat()


def build(records: list[dict]) -> tuple[dict, dict]:
    """The lists for the reader, and what portfolio/idea_record.py keeps of the day."""
    book, market, tests = _json(lake.GOLD_SOTA_PORTFOLIO), _json(lake.GOLD_MARKET_STRENGTHS), _json(lake.GOLD_MARKET_TESTS)
    today = dt.date.fromisoformat(book["as_of"])
    trend, ranks = _json(lake.GOLD_INDEX_TREND), _json(lake.GOLD_MARKET_RS)
    rated = ranks["stocks"]
    korean = {(s["market"], s["ticker"]): s["name"] for s in rated if s["market"] == "KR"}
    industries = {s["ticker"]: s["industry"] for s in rated if s["market"] == "KR"}
    known = {name: np.array(values) for name, values in market["strengths"].items()}
    dollar = pd.read_csv(lake.SILVER_PRICES / "IDX_USDKRW.csv", index_col=0, parse_dates=True)["close"].dropna()
    dollar = dollar[: pd.Timestamp(today)]
    reports = reported(today)
    pool = {f"{r['market']}_{r['ticker']}": {**r, "name": korean.get((r["market"], r["ticker"]), r["name"])} for r in reports}
    since = _untraded_since(today)
    plan, now = spec.load(STEADY).plan(), live.recent(pd.Timestamp(today))
    parts = live.decisions(plan, today, now, idea_record.decided(records, "steady", today.isoformat()), lambda day: priced(day, today, reports))
    ahead = live.decide(plan, now)
    other = trend["dual"]["KOSPI200"]
    members = {share: {"name": name, "reason": industries.get(share.removeprefix("KR_")) or ""} for share, name in other["names"].items()}
    # A share that left the reports or the index is still sold by its name.
    sold = {f"{s['market']}_{s['ticker']}": {"name": s["name"], "reason": ""} for r in records for key in ("steady", "KOSPI200") for s in r["lists"].get(key, [])}
    evidence = _json(lake.GOLD_FACTORY)
    lists = [
        {**dual("steady", plan, parts, idea_record.decided(records, "steady", since), ahead.gap, list(ahead.ranked[:WAITING]), {**sold, **pool}, known, today, today),
         "evidence": file_evidence(evidence, STEADY)},
        {**dual("KOSPI200", spec.load(KOSPI200).plan(), other["parts"], idea_record.decided(records, "KOSPI200", since), other["gap"], other["waiting"], {**sold, **members}, known,
                dt.date.fromisoformat(other["as_of"]), today), "evidence": file_evidence(evidence, KOSPI200)},
        *({"key": index, "decision": [], "trend": {**{k: state[k] for k in ("up", "next", "gap", "as_of")}, "average": INDEX_AVERAGE, "parts": []},
           "evidence": index_evidence(tests["index_trend"][index]), "waiting": [], "items": index_items(state, trend, industries, today)}
          for index, state in trend["indexes"].items() if index not in trend["dual"]),
        {"key": "signal", "decision": [], "trend": None, "evidence": None, "waiting": [], "items": signals(book, today)},
    ]
    before = leaders(reports, known, today)
    held = {(p["market"], p["ticker"]) for p in book["positions"]}
    published = {(s["market"], s["ticker"]): round(s["rs"]) for s in rated}
    for group in lists:
        for row in (*group["items"], *group["waiting"]):
            share = row["market"], row["ticker"]
            row["name"], row["held"], traded = korean.get(share, row["name"]), share in held, row.pop("traded")
            if row["rs"] is not None and row["quote_date"] == ranks["as_of"][row["market"]]:
                row["rs"] = published.get(share, row["rs"])  # of the same close: the number the other pages show
            row["traded_krw"] = None if traded is None else round(traded * (float(dollar.iloc[-1]) if row["market"] == "US" else 1), -6)
        group["waiting"].sort(key=lambda row: -(row["rs"] or 0))  # chosen by strength across both markets; the RS shown is of the share's own
    ideas = {"as_of": book["as_of"], "usdkrw": round(float(dollar.iloc[-1]), 2), "lists": lists}
    decided = {"steady": parts, "KOSPI200": other["parts"]}
    kept = {"reports": before, **{g["key"]: g["items"] for g in lists if g["key"] in trend["indexes"]}}
    for group in lists:
        if group["key"] in decided:
            wanted = {share for part in decided[group["key"]] for share in part["shares"]}
            kept[group["key"]] = [i for i in group["items"] if f"{i['market']}_{i['ticker']}" in wanted]
    return ideas, {"as_of": book["as_of"], "decided": decided, "lists": kept}


def main() -> int:
    ideas, day = build(idea_record.logs())
    idea_record.keep(day, dt.datetime.now(dt.timezone.utc))
    record = idea_record.score(idea_record.logs())
    for group in ideas["lists"]:
        group["record"] = record.get(group["key"])
    ideas["track"] = track.follow(spec.load(STEADY).plan(), "steady", idea_record.logs(), dt.date.fromisoformat(ideas["as_of"]))
    ideas["compared"] = [{"key": "reports", "record": record["reports"]}]
    # The last two closes: what the first page shows until a price arrives, and what it measures that price against.
    ideas["indices"] = {key: [{"day": f"{day:%Y-%m-%d}", "close": round(float(close), 2)} for day, close in load().tail(2).items()] for key, load in INDICES.items()}
    replace_atomic(lake.GOLD_IDEAS, lambda fh: json.dump(ideas, fh, ensure_ascii=False, indent=1, allow_nan=False))
    print(f"ideas as of {ideas['as_of']}: " + ", ".join(f"{g['key']} {len(g['items'])}" for g in ideas["lists"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
