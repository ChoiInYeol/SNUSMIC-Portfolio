"""The strategy's evening: data/gold/portfolio/ideas.json says what it holds now, data/gold/strategy/nav.json what it was worth each day.

It follows strategies/dual-momentum.toml: the strongest members of four indexes and shares with a report, each only while its
own country's index is above its average, and the all-weather funds for the places that leaves. A quarter of the money is
decided at each month end and 5, 10 and 15 sessions later (factory/live.py), so the list is the sum of four decisions.

    items      what to hold from the next open, with a price to size it by
    waiting    the strongest shares not held: bought next, once their country's index is above its average
    decision   what to sell and buy, from the evening a part is decided until Seoul has opened on it
    record     how each share it chose has done since it was first published (portfolio/idea_record.py)
    track      what the whole has earned since then, beside the KOSPI and the S&P 500 (factory/track.py)
    evidence   when the rule was made, and whether its lead since 2020 may be luck (factory/history.py)

Prices are the pipeline's own (never Naver's). A share's RS is its strength on those prices among the strengths of its
market at the last naver-stock load (data/gold/market/strengths.json).

    uv run python -m verdict.portfolio.ideas
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from collections import Counter

import numpy as np
import pandas as pd

from verdict import lake
from verdict.backtest import allweather
from verdict.backtest.trend import REPORT_MONTHS, strength
from verdict.factory import history, live, spec, track
from verdict.files import replace_atomic
from verdict.market import members
from verdict.portfolio import idea_record
from verdict.portfolio.universe import american_until, chosen_shares, index_members, listed_names
from verdict.prices.calendars import month_end, month_ended, previous_trading_day
from verdict.prices.clock import closed_bar_end
from verdict.prices.indices import load_kosdaq, load_kospi, load_nasdaq100, load_sp500, load_usdkrw
from verdict.prices.store import read_price_csv
from verdict.site.catalog import BENCHMARKS, CLUBS, INDEXES, PARKED

STALE_DAYS = 7  # a share whose last bar is older is halted or delisted
WAITING = 10
INDICES = {"KOSPI": load_kospi, "KOSDAQ": load_kosdaq, "SP500": load_sp500, "NASDAQ100": load_nasdaq100, "USDKRW": load_usdkrw}
HOME = {"KR": ("KOSPI", load_kospi), "US": ("SP500", load_sp500)}  # the index that decides for each country's shares
PRICED = 0.95  # of the index members of each country: a halted share has no price, and Yahoo may miss one
CHANGED = ("전략이 '리포트 듀얼 모멘텀'에서 '듀얼 모멘텀'으로 바뀌었습니다. 이제 학회 리포트 종목뿐 아니라 S&P 500, 나스닥 100, 코스피 200, 코스닥 150 "
           "구성 종목도 삽니다. 국내 종목은 코스피가, 미국 종목은 S&P 500이 100일선보다 높을 때만 보유합니다. ")
WAITS = "변경 없음. 종목을 고를 자료가 아직 다 들어오지 않아 보유 종목을 그대로 둡니다. 자료가 들어오면 그날 저녁에 판단합니다."


def _json(path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def quote(market: str, ticker: str, today: dt.date) -> pd.DataFrame | None:
    """The share's bars, or None when it has not traded lately."""
    path = lake.SILVER_PRICES / f"{market}_{ticker}.csv"
    bars = read_price_csv(path) if path.exists() else None
    return None if bars is None or bars.empty or (pd.Timestamp(today) - bars.index[-1]).days > STALE_DAYS else bars


def ranked(power: float, known: np.ndarray) -> int:
    return min(int(1 + round(98 * np.searchsorted(known, power) / max(len(known) - 1, 1))), 99)


def described(today: dt.date, records: list[dict], ranks: dict) -> dict[str, dict]:
    """Name of every share that can be listed, and why it may be bought: the indexes it is in and its newest report."""
    table = pd.read_csv(lake.GOLD_REPORT_PERFORMANCE, encoding="utf-8-sig", dtype={"ticker": str})
    since = (pd.Timestamp(today) - pd.DateOffset(months=REPORT_MONTHS)).strftime("%Y-%m-%d")
    table = table[(table["rating_class"] == "buy") & (table["report_date"] >= since) & table["market"].isin(["KR", "US"])].sort_values("report_date")
    reports = {f"{r.market}_{r.ticker}": f"{CLUBS[r.school]} 매수 리포트 {r.report_date.replace('-', '.')}" for r in table.itertuples()}
    out = {f"{s['market']}_{s['ticker']}": {"name": s["name"], "reason": s["reason"]} for r in records for s in r["lists"].get(idea_record.LIST, [])}
    lists, names = members.on(today) if members.known() else {}, listed_names() | {f"{r.market}_{r.ticker}": r.display_name for r in table.itertuples()}
    names |= {f"{s['market']}_{s['ticker']}": s["name"] for s in (*ranks["unranked"], *ranks["stocks"]) if s["name"] != s["ticker"]}
    for share, name in names.items():
        reasons = [*({**BENCHMARKS, **INDEXES}[index] for index, shares in lists.items() if share in shares), *([reports[share]] if share in reports else [])]
        out[share] = {"name": name, "reason": ", ".join(reasons) or out.get(share, {}).get("reason", "")}
    return out


def priced(quotes: live.Quotes, pool: set[str], levels: dict[str, pd.Series]) -> dict[str, pd.Series]:
    """Which part of each country's index members has a price of its own, on every session its index has a close of."""
    traded = pd.DataFrame(quotes.fields["volume"] > 0, index=quotes.days, columns=quotes.shares)
    return {market: traded.reindex(columns=[share for share in pool if share.startswith(market)], fill_value=False).mean(axis=1)[quotes.days.isin(level.index)]
            for market, level in levels.items()}


def lacking(day: dt.date, there: dict[str, pd.Series], loaded: str | None = None) -> str:
    """What is still missing to choose on the closes of `day`, "" when nothing is: a choice from a part of the pool is no choice.
    `loaded`: the last American session of the private database, which picks the American shares that are priced at all."""
    sessions = {market: previous_trading_day(closed_bar_end(market, day), market, inclusive=True) for market in HOME}
    if loaded is not None and loaded < sessions["US"].isoformat():
        return f"the private database ends on {loaded}, before the American close of {sessions['US']}" if loaded else "the private database, which names the index members, is not there"
    for market, session in sessions.items():
        if not (part := there[market].get(pd.Timestamp(session), 0.0)) >= PRICED:
            return f"the {HOME[market][0]} has no close of {session}, or too few of its country's index members have ({part:.0%})"
    return ""


def changes(before: list[dict], now: list[dict], names: dict[str, str], size: float) -> list[str]:
    """What a follower has to sell and buy, in words for the site and the message: all parts together, as they are traded."""
    old, new = (Counter(share for part in parts for share in part["shares"]) for parts in (before, now))
    said = [f"{what}: {', '.join(names.get(share, share[3:]) for share in which)}" for what, which in (
        ("팔 종목", [s for s in old if not new[s]]), ("줄일 종목", [s for s in old if 0 < new[s] < old[s]]),
        ("새로 살 종목", [s for s in new if not old[s]]), ("늘릴 종목", [s for s in new if 0 < old[s] < new[s]])) if which]
    if not said:
        return ["변경 없음. 보유 종목이 그대로입니다." if +new else "변경 없음. 올웨더를 계속 보유합니다."]
    was, will = (100 * (1 - size * count.total() / len(now)) for count in (old, new))
    return ([f"올웨더를 {was:g}%에서 {will:g}%로 {'줄입니다' if will < was else '늘립니다'}."] if was != will else []) + said


def item(market: str, ticker: str, name: str, reason: str, weight: float, rs: int | None, bars: pd.DataFrame, dollar: float) -> dict:
    value = (bars["close"] * bars["volume"]).tail(20).median() if "volume" in bars else np.nan
    return {"market": market, "ticker": ticker, "name": name, "price": round(float(bars["close"].iloc[-1]), 4), "quote_date": f"{bars.index[-1]:%Y-%m-%d}",
            "reason": reason, "weight_pct": round(100 * weight, 2), "rs": rs,
            "traded_krw": round(float(value) * (dollar if market == "US" else 1), -6) if value > 0 else None}


def shares(weights: dict[str, float], known_as: dict[str, dict], known: dict[str, np.ndarray], ranks: dict, dollar: float, today: dt.date) -> list[dict]:
    """The shares at these weights. One without a recent price is named in the log and left out, not guessed."""
    published = {(s["market"], s["ticker"]): round(s["rs"]) for s in ranks["stocks"]}
    out = []
    for share, weight in weights.items():
        market, ticker = share.split("_", 1)
        bars, own = quote(market, ticker, today), known_as.get(share, {"name": ticker, "reason": ""})
        if bars is None:
            print(f"::warning::{share} has no recent price and is left out of the list")
            continue
        # A share halted in its first year lacks a few days that the rule fills with the close before.
        own_days, weekdays = (strength(close.to_frame("x"))["x"].iloc[-1] for close in (bars["close"], bars["close"].asfreq("B").ffill()))
        power = own_days if np.isfinite(own_days) else weekdays
        rs = ranked(power, known[market]) if np.isfinite(power) else None
        if rs is not None and f"{bars.index[-1]:%Y-%m-%d}" == ranks["as_of"][market]:
            rs = published.get((market, ticker), rs)  # of the same close: the number the other pages show
        out.append(item(market, ticker, own["name"], own["reason"], weight, rs, bars, dollar))
    return out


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


def build(plan: spec.Plan, records: list[dict], quotes: live.Quotes, pool: set[str]) -> tuple[dict, list[dict]]:
    """What to hold on the last close of `quotes`, and the standing decision of each part of the money. `pool`: the index members it may pick."""
    today, ranks = quotes.days[-1].date(), _json(lake.GOLD_MARKET_RS)
    known = {market: np.array(values) for market, values in _json(lake.GOLD_MARKET_STRENGTHS)["strengths"].items()}
    dollar = float(load_usdkrw().dropna()[:pd.Timestamp(today)].iloc[-1])
    known_as, taken_over = described(today, records, ranks), idea_record.taken_over(records)
    levels, loaded = {market: load() for market, (_, load) in HOME.items()}, american_until()
    there = priced(quotes, pool, levels)
    parts = live.decisions(plan, today, quotes, idea_record.decided(records, today.isoformat()) or taken_over, lambda day: lacking(day, there, loaded))
    weights = {share: plan.size * count / len(parts) for share, count in Counter(share for part in parts for share in part["shares"]).items()}

    traded = idea_record.decided(records, untraded_since(today))
    before = [(traded or taken_over).get(part["after"], {"day": "", "shares": []}) for part in parts]
    fresh, words = sum(new["day"] != old["day"] for old, new in zip(before, parts)) / len(parts), []
    if fresh:
        words = [("" if traded else CHANGED) + ("자금 전부를" if fresh == 1 else f"자금의 {100 * fresh:g}%를") + " 새로 판단했습니다.",
                 *changes(before, parts, {share: own["name"] for share, own in known_as.items()}, plan.size)]
    due = [month_ended(today, part["after"]).isoformat() for part in parts]
    if any(part["day"] != day for part, day in zip(parts, due)):
        words.append(WAITS)
    now = live.decide(plan, quotes)
    ahead = [share for share in now.ahead if share not in weights] if not lacking(today, there) else []
    waiting = {share: plan.size for market in HOME for share in [s for s in ahead if s.startswith(market)][:WAITING]}
    stand = [{"next": month_end(today, part["after"]).isoformat() if part["day"] == day else day,  # a day that has passed: still to be decided
              "stocks_pct": round(100 * plan.size * len(part["shares"]), 2)} for part, day in zip(parts, due)]
    held = sorted(shares(weights, known_as, known, ranks, dollar, today), key=lambda row: (-row["weight_pct"], -(row["rs"] or 0)))
    return {
        "as_of": today.isoformat(), "usdkrw": round(dollar, 2), "decision": words,
        "trend": {"average": live.average(plan), "next": min(p["next"] for p in stand), "parts": stand,
                  "markets": [{"market": market, "index": HOME[market][0], "up": now.gap[market] > 0, "gap": round(now.gap[market], 1), "as_of": f"{level.index[-1]:%Y-%m-%d}"}
                              for market, level in levels.items()]},
        "items": held + funds(1 - sum(weights.values()), dollar, today),
        "waiting": shares(dict(sorted(waiting.items(), key=lambda pair: ahead.index(pair[0]))), known_as, known, ranks, dollar, today),
    }, parts


def main() -> int:
    found, past = spec.load(live.FOLLOWED), history.past()
    plan, day = found.plan(), max(load_kospi().index[-1], load_sp500().index[-1])
    pool = {"_".join(share) for share in index_members(day.date())}
    quotes = live.recent(day, min(day - pd.DateOffset(years=2), pd.Timestamp(past["dates"][-1])), pool | {"_".join(share) for share in chosen_shares()})
    ideas, parts = build(plan, idea_record.logs(), quotes, pool)
    idea_record.keep(ideas, parts, dt.datetime.now(dt.timezone.utc))
    records = idea_record.logs()
    line = history.line(plan, past, records, quotes)
    others = history.rivals(line.index)
    ideas["record"], ideas["track"] = idea_record.score(records), track.beside(line, others, records)
    ideas["evidence"] = history.evidence(line, others["KOSPI"], found.doc["made"])
    # The last two closes: what the first page shows until a price arrives, and what it measures that price against.
    ideas["indices"] = {key: [{"day": f"{day:%Y-%m-%d}", "close": round(float(close), 2)} for day, close in load().tail(2).items()] for key, load in INDICES.items()}
    replace_atomic(lake.GOLD_IDEAS, lambda fh: json.dump(ideas, fh, ensure_ascii=False, indent=1, allow_nan=False))
    replace_atomic(lake.GOLD_NAV, lambda fh: json.dump(history.page(line, others), fh, allow_nan=False))
    print(f"as of {ideas['as_of']}: {len(ideas['items'])} to hold; 100 on {line.index[0]:%Y-%m-%d} is {line.iloc[-1]:.2f} now (KOSPI {others['KOSPI'].iloc[-1]:.2f})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
