"""The strategy's evening: data/gold/portfolio/ideas.json says what it holds now, data/gold/strategy/nav.json what it was worth each day.

It follows strategies/steady-reports.toml: the strongest report shares while the KOSPI is above its average, the all-weather
funds for the rest of the money. A quarter of the money is decided at each month end and 5, 10 and 15 sessions later
(factory/live.py), so the list is the sum of four decisions. It has no stop.

    items      what to hold from the next open, with a price to size it by
    waiting    what would be bought if the index were up today; empty once every part holds shares
    decision   what to sell and buy, from the evening a part is decided until Seoul has opened on it
    record     how each share it chose has done since it was first published (portfolio/idea_record.py)
    track      what the whole has earned since then, beside its yardsticks (factory/track.py)
    evidence   the daily line since 2020 in a few numbers (factory/history.py)

Prices are the pipeline's own (never Naver's). A share's RS is its strength on those prices among the strengths of its
market at the last naver-stock load (data/gold/market/strengths.json).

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
from verdict.backtest.trend import REPORT_MONTHS, strength
from verdict.factory import history, live, spec, track
from verdict.files import replace_atomic
from verdict.portfolio import idea_record
from verdict.prices.calendars import month_end, month_ended, previous_trading_day
from verdict.prices.indices import load_kosdaq, load_kospi, load_nasdaq100, load_sp500, load_usdkrw
from verdict.prices.store import read_price_csv
from verdict.site.catalog import CLUBS, PARKED

STEADY = "steady-reports"  # the strategy file
STALE_DAYS = 7  # a share whose last bar is older is halted or delisted
WAITING = 10
INDICES = {"KOSPI": load_kospi, "KOSDAQ": load_kosdaq, "SP500": load_sp500, "NASDAQ100": load_nasdaq100, "USDKRW": load_usdkrw}
PRICED = 0.8  # a month is decided once this part of the Korean report shares has that day's bar
SCHOOLS = {key: name.split()[-1] for key, name in CLUBS.items()}  # 성균관대 STAR -> STAR


def _json(path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def quote(market: str, ticker: str, today: dt.date) -> pd.DataFrame | None:
    """The share's bars, or None when it has not traded lately."""
    path = lake.SILVER_PRICES / f"{market}_{ticker}.csv"
    bars = read_price_csv(path) if path.exists() else None
    return None if bars is None or bars.empty or (pd.Timestamp(today) - bars.index[-1]).days > STALE_DAYS else bars


def ranked(power: float, known: np.ndarray) -> int:
    return min(int(1 + round(98 * np.searchsorted(known, power) / max(len(known) - 1, 1))), 99)


def reported(today: dt.date) -> list[dict]:
    """The shares with a recent buy report, each with its last one."""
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


def item(market: str, ticker: str, name: str, reason: str, weight: float, rs: int | None, bars: pd.DataFrame, dollar: float) -> dict:
    value = (bars["close"] * bars["volume"]).tail(20).median() if "volume" in bars else np.nan
    return {"market": market, "ticker": ticker, "name": name, "price": round(float(bars["close"].iloc[-1]), 4), "quote_date": f"{bars.index[-1]:%Y-%m-%d}",
            "reason": reason, "weight_pct": round(100 * weight, 2), "rs": rs,
            "traded_krw": round(float(value) * (dollar if market == "US" else 1), -6) if value > 0 else None}


def shares(weights: dict[str, float], pool: dict[str, dict], known: dict[str, np.ndarray], ranks: dict, dollar: float, today: dt.date) -> list[dict]:
    """The shares at these weights, strongest first. One without a recent price is named in the log and left out, not guessed."""
    published = {(s["market"], s["ticker"]): round(s["rs"]) for s in ranks["stocks"]}
    out = []
    for share, weight in weights.items():
        market, ticker = share.split("_", 1)
        bars, own = quote(market, ticker, today), pool.get(share, {"name": ticker, "reason": ""})
        if bars is None:
            print(f"::warning::{share} has no recent price and is left out of the list")
            continue
        power = strength(bars["close"].to_frame("x"))["x"].iloc[-1]
        rs = ranked(power, known[market]) if np.isfinite(power) else None
        if rs is not None and f"{bars.index[-1]:%Y-%m-%d}" == ranks["as_of"][market]:
            rs = published.get((market, ticker), rs)  # of the same close: the number the other pages show
        out.append(item(market, ticker, own["name"], own["reason"], weight, rs, bars, dollar))
    return sorted(out, key=lambda row: (-row["weight_pct"], -(row["rs"] or 0)))


def funds(part: float, dollar: float, today: dt.date) -> list[dict]:
    """The all-weather funds with `part` of the money, each in the cheaper share of the same index where there is one."""
    out = []
    for ticker, weight in allweather.WEIGHTS.items() if part > 1e-9 else ():
        smaller = allweather.SMALLER.get(ticker, ticker)
        use = smaller if quote("US", smaller, today) is not None else ticker
        if (bars := quote("US", use, today)) is None:
            print(f"::warning::{use} has no recent price and is left out of the list")
            continue
        out.append(item("US", use, use, PARKED[ticker], weight * part, None, bars, dollar))
    return out


def untraded_since(today: dt.date) -> str:
    """The evening up to which decisions have been traded: a newer one stays on the page until Seoul has opened on it, however
    many days off lie between."""
    return (previous_trading_day(today, "KR", inclusive=True) - dt.timedelta(days=1)).isoformat()


def build(records: list[dict], quotes: live.Quotes) -> tuple[dict, list[dict]]:
    """What to hold on the last close of `quotes`, and the standing decision of each part of the money."""
    today, ranks, plan = quotes.days[-1].date(), _json(lake.GOLD_MARKET_RS), spec.load(STEADY).plan()
    known = {market: np.array(values) for market, values in _json(lake.GOLD_MARKET_STRENGTHS)["strengths"].items()}
    dollar = float(load_usdkrw().dropna()[:pd.Timestamp(today)].iloc[-1])
    korean = {s["ticker"]: s["name"] for s in ranks["stocks"] if s["market"] == "KR"}
    reports = reported(today)
    parts = live.decisions(plan, today, quotes, idea_record.decided(records, today.isoformat()), lambda day: priced(day, today, reports))
    ahead = live.decide(plan, quotes)

    # A share that left the reports is still sold by its name.
    pool = {f"{s['market']}_{s['ticker']}": {"name": s["name"], "reason": ""} for r in records for s in r["lists"].get("steady", [])}
    pool |= {f"{r['market']}_{r['ticker']}": {**r, "name": korean.get(r["ticker"], r["name"]) if r["market"] == "KR" else r["name"]} for r in reports}
    weights: dict[str, float] = {}
    for part in parts:
        for share in part["shares"]:
            weights[share] = weights.get(share, 0.0) + plan.size / len(parts)
    before, words = idea_record.decided(records, untraded_since(today)), []
    for part in parts:
        last = before.get(part["after"])
        if last and last["day"] != part["day"]:
            words += [f"자금의 {len(parts)}분의 1을 새로 판단했습니다.", *decision(last, part, {s: row["name"] for s, row in pool.items()}, plan.size)]
    due = [(p["up"], month_ended(today, p["after"]).isoformat(), p) for p in parts]  # the second of each: its last deciding day by the calendar
    stand = [{"up": up, "next": month_end(today, p["after"]).isoformat() if p["day"] == day else day} for up, day, p in due]  # a day that passed: still to be decided
    return {
        "as_of": today.isoformat(), "usdkrw": round(dollar, 2), "decision": words,
        "trend": {"up": any(p["up"] for p in parts), "next": min(p["next"] for p in stand), "gap": round(ahead.gap, 1), "as_of": f"{load_kospi()[:pd.Timestamp(today)].index[-1]:%Y-%m-%d}",
                  "average": live.average(plan), "parts": stand},
        "items": shares(weights, pool, known, ranks, dollar, today) + funds(1 - sum(weights.values()), dollar, today),
        "waiting": [] if all(p["up"] for p in parts) else shares(dict.fromkeys(ahead.ranked[:WAITING], plan.size), pool, known, ranks, dollar, today),
    }, parts


def main() -> int:
    plan, made = spec.load(STEADY).plan(), spec.load(STEADY).doc["made"]
    quotes = live.recent(max(load_kospi().index[-1], load_sp500().index[-1]))
    ideas, parts = build(idea_record.logs(), quotes)
    idea_record.keep(ideas, parts, dt.datetime.now(dt.timezone.utc))
    records = idea_record.logs()
    ideas["record"], ideas["track"] = idea_record.score(records), track.follow(plan, records, quotes)
    line = history.line(plan, quotes, ideas["track"])
    others = history.rivals(line.index)
    ideas["evidence"] = history.evidence(line, others["KOSPI"], made)
    # The last two closes: what the first page shows until a price arrives, and what it measures that price against.
    ideas["indices"] = {key: [{"day": f"{day:%Y-%m-%d}", "close": round(float(close), 2)} for day, close in load().tail(2).items()] for key, load in INDICES.items()}
    replace_atomic(lake.GOLD_IDEAS, lambda fh: json.dump(ideas, fh, ensure_ascii=False, indent=1, allow_nan=False))
    replace_atomic(lake.GOLD_NAV, lambda fh: json.dump(history.page("steady", line, others), fh, allow_nan=False))
    print(f"as of {ideas['as_of']}: {len(ideas['items'])} to hold, {ideas['evidence']['cagr_pct']}% a year since {ideas['evidence']['start']} (KOSPI {ideas['evidence']['index_cagr_pct']}%)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
