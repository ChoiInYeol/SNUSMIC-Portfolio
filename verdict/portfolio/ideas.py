"""The evening of the followed strategies (factory/followed.py): data/gold/portfolio/ideas.json says what each holds now,
data/gold/strategy/nav.json what each was worth every day.

`top3`: the three American index members that rose most, looked at each week. `dual`: the strongest members of four indexes and
shares with a report, each only while its own country's index is above its average, and the all-weather funds for the places
that leaves; a quarter of the money is decided at each month end and 5, 10 and 15 sessions later (factory/live.py), so its list
is the sum of four decisions. Of each:

    as_of      the close it stands on, New York's last for a rule of American shares alone
    next       the close that decides next; one that has passed is still to be decided
    told       the day in Korea on which what stands now was first told
    trades     what to sell and buy in each market, from the evening it is told until the session has ended at whose open it is done
    news       what else to know on a strategy's first evenings
    items      what to hold from the next open, with a price to size it by; `signal`: when it was bought, and what it has made since
    signal     what the whole has made since the first of what is held now was bought (portfolio/signals.py)
    leaving    what is held until the next open
    sold       what was sold within a year, and what that brought
    waiting    the strongest shares not held: bought next, of `dual` once their country's index is above its average. Empty while the
               prices of too many index members are missing to rank them; then no share has a rank either
    trend      where the indexes and the four parts stand, for a rule that asks for the average
    record     how each share it chose has done since it was first published (portfolio/idea_record.py)
    track      what the whole has earned since then, beside two indexes (factory/track.py)
    evidence   when the rule was made, and whether its lead since 2020 may be luck (factory/history.py)

Prices are the pipeline's own (never Naver's). A share's RS is its strength on those prices among the strengths of its market
at the last naver-stock load (data/gold/market/strengths.json); `rank` and `gain_pct` are its place in the strategy's own order
now and the mean return that puts it there.

    uv run python -m verdict.portfolio.ideas
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from collections import Counter
from dataclasses import dataclass

import numpy as np
import pandas as pd

from verdict import lake
from verdict.backtest import allweather
from verdict.backtest.trend import REPORT_MONTHS, strength
from verdict.factory import history, live, track
from verdict.factory.followed import FOLLOWED, Followed
from verdict.factory.spec import Plan
from verdict.files import replace_atomic
from verdict.market import members
from verdict.portfolio import idea_record, signals
from verdict.portfolio.universe import american_until, chosen_shares, index_members, listed_names
from verdict.prices.calendars import first_open, market_open, previous_trading_day
from verdict.prices.clock import closed_bar_end
from verdict.prices.indices import load_kosdaq, load_kospi, load_nasdaq100, load_sp500, load_usdkrw
from verdict.prices.store import read_price_csv
from verdict.site.catalog import BENCHMARKS, CLUBS, INDEXES, PARKED

STALE_DAYS = 7  # a share whose last bar is older is halted or delisted
WAITING = 10
INDICES = {"KOSPI": load_kospi, "KOSDAQ": load_kosdaq, "SP500": load_sp500, "NASDAQ100": load_nasdaq100, "USDKRW": load_usdkrw}
HOME = {"KR": ("KOSPI", load_kospi), "US": ("SP500", load_sp500)}  # each country's own index: its closes are its sessions, and it decides for its shares
PRICED = 0.95  # of the index members of each country: a halted share has no price, and Yahoo may miss one
BEGUN = {"dual": "전략이 '리포트 듀얼 모멘텀'에서 '듀얼 모멘텀'으로 바뀌었습니다. 이제 학회 리포트 종목뿐 아니라 S&P 500, 나스닥 100, 코스피 200, 코스닥 150 "
                 "구성 종목도 삽니다. 국내 종목은 코스피가, 미국 종목은 S&P 500이 100일선보다 높을 때만 보유합니다.",
         "top3": "새로 알리기 시작한 전략입니다."}  # until its first decision has been traded


@dataclass(frozen=True)
class Known:
    """What one evening knows of all shares, whichever strategy holds them."""
    names: dict[str, dict]            # what a share is called, and why it may be bought
    ranks: dict                       # gold/market/rs.json
    strengths: dict[str, np.ndarray]  # of the shares of each market, to rank others by
    dollar: float
    pool: set[str]                    # the index members that may be bought and have been priced
    loaded: str                       # the last American session of the private database, which found them
    recorded: dict[str, tuple[str, float]]  # the close and the price at which a share was last recorded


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
    out = {f"{s['market']}_{s['ticker']}": {"name": s["name"], "reason": s["reason"]} for r in records for s in r["shares"]}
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
    """What is still missing to choose on the closes of `day` in the countries of `there`, "" when nothing is: a choice from a part of the
    pool is no choice. `loaded`: the last American session of the private database, which picks the American shares that are priced
    at all. It loads before New York closes, so it may be one session behind (universe.STRONGEST allows for it), but not more."""
    sessions = {market: previous_trading_day(closed_bar_end(market, day), market, inclusive=True) for market in there}
    if loaded is not None and loaded < previous_trading_day(sessions["US"], "US").isoformat():
        return f"the private database ends on {loaded}, more than a session before the American close of {sessions['US']}" if loaded else "the private database, which names the index members, is not there"
    for market, session in sessions.items():
        if not (part := there[market].get(pd.Timestamp(session), 0.0)) >= PRICED:
            return f"the {HOME[market][0]} has no close of {session}, or too few of its country's index members have ({part:.0%})"
    return ""


def changes(plan: Plan, market: str, before: list[dict], now: list[dict], names: dict[str, str]) -> dict:
    """What a follower sells and buys in one market, all parts of the money together: in words for the site and the message, and the
    shares that leave and join. The all-weather funds trade in New York."""
    old, new = (Counter(share for part in parts for share in part["shares"]) for parts in (before, now))

    def called(shares: list[str]) -> str:
        return ", ".join(names.get(share, share[3:]) for share in shares)
    sell, less, buy, more = ([s for s in count if s.startswith(market) and asked(s)] for count, asked in (
        (old, lambda s: not new[s]), (old, lambda s: 0 < new[s] < old[s]), (new, lambda s: not old[s]), (new, lambda s: 0 < old[s] < new[s])))
    lines = [f"{what}: {called(which)}" for what, which in (("팔 종목", sell), ("줄일 종목", less), ("새로 살 종목", buy), ("늘릴 종목", more)) if which]
    if plan.parked == "cash":
        kept = [s for s in new if old[s]]
        lines += [f"계속 보유할 종목: {called(kept)}. {len(new)}종목의 금액이 다시 같아지게 사고팝니다."] if lines and kept else []
    elif market == "US":
        was, will = (100 * (1 - plan.size * count.total() / len(now)) for count in (old, new))
        lines = ([f"올웨더를 {was:g}%에서 {will:g}%로 {'줄입니다' if will < was else '늘립니다'}."] if was != will else []) + lines
    return {"lines": lines, "sell": [s[3:] for s in sell], "buy": [s[3:] for s in buy]}


def item(market: str, ticker: str, name: str, reason: str, weight: float, bars: pd.DataFrame, dollar: float, rs: int | None = None, rank: int | None = None, gain: float | None = None) -> dict:
    value = (bars["close"] * bars["volume"]).tail(20).median() if "volume" in bars else np.nan
    return {"market": market, "ticker": ticker, "name": name, "price": round(float(bars["close"].iloc[-1]), 4), "quote_date": f"{bars.index[-1]:%Y-%m-%d}",
            "reason": reason, "weight_pct": round(100 * weight, 2), "rs": rs, "rank": rank, "gain_pct": None if gain is None else round(100 * gain, 1),
            "traded_krw": round(float(value) * (dollar if market == "US" else 1), -6) if value > 0 else None, "signal": None}


def shares(weights: dict[str, float], ahead: tuple[str, ...], score: dict[str, float], known: Known, today: dt.date) -> list[dict]:
    """The shares at these weights, strongest first: `ahead` says how they rank, and is empty while too few are priced to say it. One without
    a recent price stands at the one it was recorded at, for whoever holds it has to know that it still belongs to the list; without that
    too it is named in the log and left out, not guessed."""
    published, places = {(s["market"], s["ticker"]): round(s["rs"]) for s in known.ranks["stocks"]}, {share: k for k, share in enumerate(ahead, 1)}
    out = []
    for share, weight in weights.items():
        market, ticker = share.split("_", 1)
        bars, own, rs = quote(market, ticker, today), known.names.get(share, {"name": ticker, "reason": ""}), published.get((market, ticker))
        if bars is None and rs is not None and share in known.recorded:
            day, close = known.recorded[share]
            print(f"::warning::{share} has no recent price and is shown at the close of {day}")
            bars = pd.DataFrame({"close": [close]}, index=[pd.Timestamp(day)])
        elif bars is None:
            print(f"::warning::{share} has no recent price and is left out of the list")
            continue
        elif rs is None or f"{bars.index[-1]:%Y-%m-%d}" != known.ranks["as_of"][market]:  # else of the same close: the number the other pages show
            # A share halted in its first year lacks a few days that the rule fills with the close before.
            own_days, weekdays = (strength(close.to_frame("x"))["x"].iloc[-1] for close in (bars["close"], bars["close"].asfreq("B").ffill()))
            power = own_days if np.isfinite(own_days) else weekdays
            rs = ranked(power, known.strengths[market]) if np.isfinite(power) else None
        out.append(item(market, ticker, own["name"], own["reason"], weight, bars, known.dollar, rs, places.get(share), score.get(share) if ahead else None))
    return sorted(out, key=lambda row: (-row["weight_pct"], row["rank"] or len(places) + 1))


def funds(part: float, dollar: float, today: dt.date) -> list[dict]:
    """The all-weather funds with `part` of the money, each in the cheaper share of the same index where there is one."""
    out = []
    for ticker, weight in allweather.WEIGHTS.items() if part > 1e-9 else ():
        smaller = allweather.SMALLER.get(ticker, ticker)
        use = smaller if quote("US", smaller, today) is not None else ticker
        if (bars := quote("US", use, today)) is None:
            print(f"::warning::{use} has no recent price and is left out of the list")
            continue
        out.append(item("US", use, use, PARKED[ticker], weight * part, bars, dollar))
    return out


def build(one: Followed, records: list[dict], quotes: live.Quotes, known: Known, moment: dt.datetime) -> tuple[dict, list[dict]]:
    """What to hold on the last close of `quotes`, and the standing decision of each part of the money. `records`: the strategy's own, as
    idea_record.logs gives them. `moment`: when it is told, for a market trades it at its first open after that."""
    plan, today, taken_over = one.plan, quotes.days[-1].date(), idea_record.taken_over(one)
    levels = {market: load() for market, (_, load) in HOME.items() if market in one.markets}
    there = priced(quotes, known.pool, levels)
    parts = live.decisions(plan, today, quotes, idea_record.decided(records, today.isoformat()) or taken_over, lambda day: lacking(day, there, known.loaded))
    weights = {share: plan.size * count / len(parts) for share, count in Counter(share for part in parts for share in part["shares"]).items()}

    told, traded = idea_record.told(records, parts) or moment, {market: idea_record.traded(records, market, moment) for market in one.markets}
    trades, names = [], {share: own["name"] for share, own in known.names.items()}
    for market in sorted(one.markets, key=lambda market: market_open(first_open(told, market), market)):
        before = [(traded[market] or taken_over).get(part["after"], {"shares": []}) for part in parts]
        if (own := changes(plan, market, before, parts, names))["lines"]:
            trades.append({"market": market, "day": first_open(told, market).isoformat(), **own})
    due = [live.period_ended(plan, today, part["after"]).isoformat() for part in parts]
    now = live.decide(plan, quotes)
    ahead = () if lacking(today, there) else now.ahead
    waiting = {share: plan.size for market in levels for share in [s for s in ahead if s.startswith(market) and s not in weights][:WAITING]}
    stand = [{"next": live.period_end(plan, today, part["after"]).isoformat() if part["day"] == day else day,  # a day that has passed: still to be decided
              "stocks_pct": round(100 * plan.size * len(part["shares"]), 2)} for part, day in zip(parts, due)]
    return {
        "as_of": today.isoformat(), "next": min(p["next"] for p in stand), "told": told.astimezone(idea_record.KST).date().isoformat() if all(part["day"] for part in parts) else None,
        "trades": trades, "news": None if all(traded.values()) else BEGUN[one.key],
        "trend": {"average": live.average(plan), "parts": stand,
                  "markets": [{"market": market, "index": HOME[market][0], "up": now.gap[market] > 0, "gap": round(now.gap[market], 1), "as_of": f"{level.index[-1]:%Y-%m-%d}"}
                              for market, level in levels.items()]} if now.gap else None,
        "items": shares(weights, ahead, now.score, known, today) + (funds(1 - sum(weights.values()), known.dollar, today) if plan.parked == "allweather" else []),
        "waiting": shares(waiting, ahead, now.score, known, today),
    }, parts


def main() -> int:
    day, pasts, moment = max(load_kospi().index[-1], load_sp500().index[-1]), {one.key: history.past(one) for one in FOLLOWED}, dt.datetime.now(dt.timezone.utc)
    today, pool = day.date(), {"_".join(share) for share in index_members(day.date())}
    quotes = live.recent(day, min(day - pd.DateOffset(years=2), *(pd.Timestamp(past["parts"][0]["day"]) for past in pasts.values())), pool | {"_".join(share) for share in chosen_shares()})
    ranks, dollar = _json(lake.GOLD_MARKET_RS), float(load_usdkrw().dropna()[:day].iloc[-1])
    records = [record for one in FOLLOWED for record in idea_record.logs(one)]
    known = Known(described(today, records, ranks), ranks, {market: np.array(values) for market, values in _json(lake.GOLD_MARKET_STRENGTHS)["strengths"].items()}, dollar, pool, american_until(),
                  {f"{s['market']}_{s['ticker']}": (r["as_of"], s["price"]) for r in sorted(records, key=lambda r: r["as_of"]) for s in r["shares"]})
    out, lines = {}, {}
    for one in FOLLOWED:
        ideas, parts = build(one, idea_record.logs(one), quotes.only(one.markets), known, moment)
        idea_record.keep(one, ideas, parts, moment)
        out[one.key], lines[one.key] = ideas, history.line(one, pasts[one.key], idea_record.logs(one), quotes)
    others = history.rivals(lines[FOLLOWED[0].key].index)
    for one in FOLLOWED:
        records, line = idea_record.logs(one), lines[one.key]
        out[one.key] |= {**signals.of(one, out[one.key]["items"], [*history.decisions(pasts[one.key]), *records], known.names, quotes),
                         "record": idea_record.score(one, records), "track": track.beside(track.follow(one, records, quotes), others, one.against) if records else None,
                         "evidence": history.evidence(line, others[one.against[0]], one.spec.doc["made"])}
        print(f"{one.key} as of {out[one.key]['as_of']}: {len(out[one.key]['items'])} to hold; 100 on {line.index[0]:%Y-%m-%d} is {line.iloc[-1]:.2f} now ({one.against[0]} {others[one.against[0]].iloc[-1]:.2f})")
    # The last two closes: what the first page shows until a price arrives, and what it measures that price against.
    indices = {key: [{"day": f"{day:%Y-%m-%d}", "close": round(float(close), 2)} for day, close in load().tail(2).items()] for key, load in INDICES.items()}
    replace_atomic(lake.GOLD_IDEAS, lambda fh: json.dump({"as_of": today.isoformat(), "usdkrw": round(dollar, 2), "indices": indices, "strategies": out}, fh, ensure_ascii=False, indent=1, allow_nan=False))
    replace_atomic(lake.GOLD_NAV, lambda fh: json.dump(history.page(lines, others), fh, allow_nan=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
