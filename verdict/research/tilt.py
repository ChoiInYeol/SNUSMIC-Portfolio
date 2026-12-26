"""More money in the held shares with good news on profits: does it earn more than equal money, after costs?

    uv run va research earnings                 # the variants that official filings allow
    uv run va research earnings FILE ...        # and A1, A2 from files of forecasts and results (va research input)

The shares held never change, only how the money is split among those of them that can be judged, so whatever differs from E0
(evening.py) is owed to the news. The same doubled weights dealt a thousand times at random say how much luck alone moves.
Conditions and the rule for reading the result: manifest.toml. Tables: cache/research/out/earnings.
"""
from __future__ import annotations

import functools
import itertools
import os
import zlib
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import numpy as np
import pandas as pd

from verdict import lake
from verdict.backtest import costs
from verdict.factory import panel as panels
from verdict.factory import study, windows
from verdict.prices.indices import load_kospi, load_sp500
from verdict.research import evening, filings, manifest
from verdict.research.curve import YEAR, measure

PLAN = manifest.plan()["earnings"]
FOLDER = manifest.OUT / "earnings"
VALID = 63                  # sessions of its own market for which news counts
NEXT_TO_NOTHING = 1e-9      # a share that gets no money stays on the list of those held
NEAR = "0.85 * max(high, 252)"
THREADS = min(12, os.cpu_count() or 1)
ROUND_TRIP = costs.BASE.buy + costs.BASE.sell + 2 * costs.BASE.park  # of selling one share and buying another, the way through the funds included
RULES = {v["id"]: v["rule"] for v in manifest.variants()}
COLUMNS = ["share", "end", "last", "known", "good", "why"]
START = {"KR": "2016-01-01", "US": "2017-01-01"}
NOTHING, OLD, BELOW, NO_HIGH, FOREIGN, NO_ITEM, NO_RESULTS, NO_NUMBER, NEVER_TOLD = (
    "아직 알려진 실적이 없음", "알려진 지 63거래일이 지남", "실적 직전 종가가 1년 최고가의 85%에 못 미침", "1년 치 고가가 없음", "미국에 분기 보고서를 내지 않는 외국 회사", "영업이익을 따로 신고하지 않음", "실적 발표(8-K 2.02)가 없음", "SEC 번호를 찾지 못함",
    "잠정실적을 공시한 적이 없음")
SOURCE = {"F3-US": filings.results, "F3-KR": filings.korean_results, "F4-KR": filings.korean_told, "F5-KR": filings.korean_told}  # the others: korean() and american()
LISTED = ("F3-KR", "F4-KR", "F5-KR")  # need the list of disclosures, which takes a key


# ── What is good news ────────────────────────────────────────────────────────

def news(variant: str, table: pd.DataFrame | None = None) -> pd.DataFrame:
    """share, end (of the quarter, or the moment of the results), last (the close before the news), known (the close at which it
    counts), good (1, 0, or none) and why there is none. `table`: other news than the variant's own, judged by the same rule.

    A share that was not near its high before the news cannot be judged and keeps its weight. The conditions can also be read so that
    it is judged and its news is not good; `variant` with -low at its end takes them that way, and both are reported."""
    kind, market, *low = variant.split("-")
    if table is None:
        table = SOURCE.get(f"{kind}-{market}", filings.korean if market == "KR" else filings.american)()
    table = table[table["share"].isin(set(whole().shares)) & (table["known"] <= whole().days[-1])].reset_index(drop=True)
    if kind == "F3":
        good, table = beat(table), table.assign(end=table["accepted"], why="")
    else:
        good = (table["now"] > table["before"]).astype(float).where(table["why"] == "")
    return require_high(table.assign(good=good), bool(low)) if kind not in ("F2", "F5") else table.assign(good=good)[COLUMNS]


def require_high(table: pd.DataFrame, low: bool) -> pd.DataFrame:
    """Only news of shares that were near their high before it; with `low` the others are judged and count as not good."""
    near, open_yet = at_close(table, near_high()), table["why"] == ""
    good = (table["good"] * near).where(near.notna()) if low else table["good"].where(near == 1)
    why = table["why"].mask(open_yet & near.isna(), NO_HIGH)
    return table.assign(good=good, why=why if low else why.mask(open_yet & (near == 0), BELOW))[COLUMNS]


@functools.cache
def whole() -> panels.Panel:
    return panels.load("POOL")


@functools.cache
def near_high() -> np.ndarray:
    """1 where a close is at least 85% of the highest price of 252 sessions, 0 where it is not, none where there are fewer."""
    f = study.formulas("POOL")
    return np.where(np.isfinite(f(NEAR)), f.test(f"close >= {NEAR}"), np.nan)


def markets(days: pd.DatetimeIndex, shares: list[str]) -> dict[str, np.ndarray]:
    """The rows on which each market was open. In a list of one country every row is a session."""
    return {shares[own[0]][:2]: rows for rows, own in panels.sessions(days, shares) if len(own)} or {shares[0][:2]: np.arange(len(days))}


def at_close(table: pd.DataFrame, field: np.ndarray, when: str = "last") -> pd.Series:
    """What a field said of each share at the close `when`."""
    p = whole()
    column = pd.Series(range(len(p.shares)), index=p.shares)
    return pd.Series(field[p.days.searchsorted(table[when]), table["share"].map(column).to_numpy()], index=table.index)


def beat(table: pd.DataFrame) -> pd.Series:
    """1 where the share did better than its country's index from `last` to `known`."""
    p = whole()
    close, home = np.asarray(p.fields["close"]), np.asarray(p.fields["home"])
    own, index = (at_close(table, x, "known") / at_close(table, x, "last") for x in (close, home))
    return (own > index).astype(float).where(own.notna() & index.notna())


# ── Who can be judged on which evening ───────────────────────────────────────

@dataclass(frozen=True)
class Evenings:
    """For each evening and share, the row in `events` of the newest news known (-1: none), and whether it still counts."""
    events: pd.DataFrame
    which: np.ndarray
    fresh: np.ndarray

    def good(self) -> np.ndarray:
        value = np.append(self.events["good"].to_numpy(float), np.nan)[self.which]
        return np.where(self.fresh, value, np.nan)


def known(t: evening.Table, events: pd.DataFrame) -> Evenings:
    """News of an older quarter never takes the place of a newer one. American columns one row down, as in the table itself."""
    events = events.sort_values(["share", "known", "end"], kind="stable").reset_index(drop=True)
    which, fresh = np.full(t.score.shape, -1), np.zeros(t.score.shape, bool)
    column, days = {share: j for j, share in enumerate(t.shares)}, len(t.days)
    at, open_days = t.days.searchsorted(events["known"]), markets(t.days, t.shares)
    for share, own in events.groupby("share", sort=False):
        if share not in column:
            continue
        j, rows = column[share], open_days[share[:2]]
        own = own[own["end"] >= own["end"].cummax()].drop_duplicates("known", keep="last")
        for e in own.index:
            row = at[e]
            if row >= days:
                continue
            last = rows.searchsorted(row) + VALID + 1  # the session at which it is too old
            which[row:, j] = e
            fresh[row:, j] = False
            fresh[row:rows[last] if last < len(rows) else days, j] = True
    if t.american.any():
        which[1:, t.american], which[0, t.american] = which[:-1, t.american].copy(), -1
        fresh = evening.down(fresh, t.american)
    return Evenings(events, which, fresh)


# ── The tilt ─────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Deal:
    """The judged shares of every decision on which not all are alike: there alone the tilt changes something."""
    group: np.ndarray    # which decision
    row: np.ndarray
    column: np.ndarray
    good: np.ndarray

    def weights(self, good: np.ndarray, rest: float = 1.0) -> np.ndarray:
        """Twice the money for good news, then scaled so that the judged shares of a decision weigh together what they did."""
        m = np.where(good == 1, 2.0, rest)
        return m * (np.bincount(self.group) / np.bincount(self.group, m))[self.group]

    def shuffled(self, rng: np.random.Generator) -> np.ndarray:
        """The same number of doubled weights in every decision, dealt at random among its judged shares."""
        return self.good[np.lexsort((rng.random(len(self.group)), self.group))]

    def best(self, key: np.ndarray) -> np.ndarray:
        """The same number of doubled weights in every decision, for the shares with the highest `key`."""
        size, out = np.bincount(self.group), np.zeros(len(key))
        place = np.arange(len(key)) - np.repeat(np.cumsum(size) - size, size)
        out[np.lexsort((-key, self.group))] = place < np.bincount(self.group, self.good)[self.group]
        return out


def deal(chosen: list[dict[int, np.ndarray]], good: np.ndarray, start: int) -> Deal:
    rows = []
    for mine in chosen:
        for row, own in mine.items():
            judged = own[np.isfinite(good[row, own])]
            if row >= start and len(set(good[row, judged])) == 2:
                rows.append((row, judged))
    return Deal(np.repeat(np.arange(len(rows)), [len(own) for _, own in rows]), np.repeat([row for row, _ in rows], [len(own) for _, own in rows]),
                np.concatenate([own for _, own in rows]), np.concatenate([good[row, own] for row, own in rows])) if rows else Deal(*(np.zeros(0, int) for _ in range(3)), np.zeros(0))


def raw(t: evening.Table) -> np.ndarray:
    """Equal weights, as the engine takes them."""
    return np.where(np.isfinite(t.score), 1.0, np.nan)


def tilted(t: evening.Table, d: Deal, goods: list[np.ndarray], rows: list[int], rest: float = 1.0) -> np.ndarray:
    """What the money had become on each of `rows` for every way of handing out the good news in `goods`, several at a time."""
    each, days = evening.runner(t), t.days[t.first:]

    def some(k: int) -> np.ndarray:
        weights, out = raw(t), []
        for good in goods[k::THREADS]:
            weights[d.row, d.column] = d.weights(good, rest)
            out.append(evening.together(each(weights), days)[rows])
        return np.array(out).reshape(-1, len(rows))
    found = np.empty((len(goods), len(rows)))
    with ThreadPoolExecutor(THREADS) as pool:
        for k, part in enumerate(pool.map(some, range(THREADS))):
            found[k::THREADS] = part
    return found


# ── What came after the news, and before it could be traded ──────────────────

def moves(events: pd.DataFrame, held: np.ndarray) -> pd.DataFrame:
    """For each piece of news about a share that was in the pool that day, in % over its own country's index: `before`, from the end of
    the quarter (for F3 from the last close before the results) to the first open at which it could be traded, and after 5, 21 and 63
    sessions from there. `held`: the strategy owned the share that evening."""
    p, t = whole(), evening.baseline()[0]
    columns, small = {s: j for j, s in enumerate(p.shares)}, {s: j for j, s in enumerate(t.shares)}
    opened, close, home, member = (np.asarray(x) for x in (p.fields["open"], pd.DataFrame(np.asarray(p.fields["close"])).ffill().to_numpy(), p.fields["home"], p.member))
    open_days, out = markets(p.days, p.shares), []
    for e in events[events["good"].notna()].itertuples():
        j, us = columns[e.share], e.share.startswith("US_")
        rows, row = open_days[e.share[:2]], int(p.days.searchsorted(e.known))
        k = int(rows.searchsorted(row))
        if row >= len(p.days) or not member[row, j]:
            continue
        first = next((m for m in range(k + 1, min(k + 6, len(rows))) if p.trade_open[rows[m], j] > 0), None)
        if first is None:
            continue
        price, level = opened[rows[first], j], home[rows[first - 1], j]
        after = {h: 100 * (close[rows[first + h - 1], j] / price - home[rows[first + h - 1], j] / level) if first + h - 1 < len(rows) else np.nan for h in PLAN["sessions"]}
        since = int(p.days.searchsorted(min(e.end.normalize(), e.last), side="right")) - 1
        evening_row = row + us
        out.append((e.share, e.known, e.good, bool(e.share in small and evening_row < len(p.days) and held[evening_row, small[e.share]]),
                    100 * (price / close[since, j] - level / home[since, j]), *after.values()))
    return pd.DataFrame(out, columns=["share", "known", "good", "held", "before", *PLAN["sessions"]])


def by_quarter(own: pd.DataFrame, field) -> dict:
    """Good news less the rest, quarter by quarter: news of one season is one observation, however many shares it is about."""
    own = own.dropna(subset=[field])
    each = own.assign(quarter=own["known"].dt.to_period("Q")).groupby(["quarter", "good"])[field].mean().unstack().reindex(columns=[0.0, 1.0]).dropna()
    gap = each[1.0] - each[0.0]
    return {"news": len(own), "good": int(own["good"].sum()), "quarters": len(gap), "after good": each[1.0].mean(), "after the rest": each[0.0].mean(), "gap": gap.mean(),
            "error": gap.std(ddof=1) / len(gap) ** .5 if len(gap) > 1 else np.nan, "quarters ahead": int((gap > 0).sum())}


def owned(t: evening.Table, chosen: list[dict[int, np.ndarray]]) -> np.ndarray:
    """Whether any part of the money holds a share, evening by evening."""
    out = np.zeros(t.score.shape, bool)
    for mine in chosen:
        rows = sorted(mine)
        for row, until in zip(rows, [*rows[1:], len(t.days)]):
            out[row:until, mine[row]] = True
    return out


def around_results(events: pd.DataFrame) -> pd.DataFrame:
    """For American news from 10-Q and 10-K, in % over the index: how the price moved when the results were announced, and from then
    to the first open after the filing. A look at what was missed, not a rule."""
    p, told = whole(), filings.results()
    columns = {s: j for j, s in enumerate(p.shares)}
    close, home, opened = (np.asarray(p.fields[k]) for k in ("close", "home", "open"))
    rows, days, out = markets(p.days, p.shares)["US"], {share: own for share, own in told.groupby("share")}, []
    for e in events[events["good"].notna()].itertuples():
        row, j = int(p.days.searchsorted(e.known)), columns[e.share]
        own = days.get(e.share)
        if own is None or row >= len(p.days) or not p.member[row, j] or rows.searchsorted(row) + 1 >= len(rows):
            continue
        own = own[(own["accepted"] > e.end) & (own["last"] <= e.last)]
        if own.empty:
            continue
        a, b = (int(p.days.searchsorted(own.iloc[-1][k])) for k in ("last", "known"))
        first = rows[rows.searchsorted(row) + 1]
        b = min(b, row)
        out.append((e.share, e.known, e.good, 100 * (close[b, j] / close[a, j] - home[b, j] / home[a, j]), 100 * (opened[first, j] / close[b, j] - home[row, j] / home[b, j]),
                    int(rows.searchsorted(first) - rows.searchsorted(b))))
    return pd.DataFrame(out, columns=["share", "known", "good", "announced", "until the filing", "sessions"])


# ── Reading it ───────────────────────────────────────────────────────────────

def held_and_judged(t: evening.Table, chosen: list[dict[int, np.ndarray]], e: Evenings, variant: str, start: int) -> pd.DataFrame:
    """Every share of the variant's market in every decision: judged or why not."""
    kind, market = variant.split("-")[:2]
    seen, good, out = set(e.events["share"]), e.good(), []

    @functools.cache
    def silent(share: str) -> str:
        if share in seen or market == "KR":
            return NEVER_TOLD if kind == "F3" and share not in seen else NOTHING
        if share not in filings.ciks():
            return NO_NUMBER
        kinds = filings.forms(share)
        return FOREIGN if "10-Q" not in kinds else NO_RESULTS if kind == "F3" else NO_ITEM
    for part, mine in enumerate(chosen):
        for row, own in mine.items():
            for j in own[t.american[own] == (market == "US")] if row >= start else ():
                event = e.which[row, j]
                why = "" if np.isfinite(good[row, j]) else silent(t.shares[j]) if event < 0 else OLD if not e.fresh[row, j] else e.events["why"].iat[event]
                out.append((part, row, t.days[row].year, t.shares[j], event, good[row, j], why))
    return pd.DataFrame(out, columns=["part", "row", "year", "share", "event", "good", "why"])


def reading(ahead: float, place: float, without_share: float, without_year: float, after: list[float]) -> str:
    """The rule of the manifest, word for word. The returns after the news point the same way when good news did better than the rest
    after each of the three spans, over all shares of the pool."""
    if ahead > 0 and place >= 90 and without_share > 0 and without_year > 0 and all(gap > 0 for gap in after):
        return "useful"
    return "useless" if ahead < 0 and place < 50 else "open"


def by_year(own: pd.Series, base: pd.Series) -> pd.DataFrame:
    """Growth of both lines in each calendar year, the first and last as far as they go, and the log of one over the other."""
    def growth(values: pd.Series) -> pd.Series:
        ends = values.groupby(values.index.year).last()
        return ends / ends.shift(1).fillna(values.iloc[0])
    last = own.index.to_series().groupby(own.index.year).last()
    span = (last - last.shift(1).fillna(own.index[0])).dt.days / YEAR
    out = pd.DataFrame({"E0": growth(base), "tilt": growth(own), "span": span})
    return out.assign(log=np.log(out["tilt"] / out["E0"]))[out["span"] > 0]


def monthly(own: pd.Series, base: pd.Series) -> pd.Series:
    """The log of one line's growth over the other's in each month."""
    return np.log(own / base).groupby(own.index.to_period("M")).last().diff().dropna()


def by_state(own: pd.Series, base: pd.Series, market: str) -> list[dict]:
    """The difference in the project's four states of the market, by the line's own index at the close before each month."""
    months = monthly(own, base)
    state = windows.states(load_kospi() if market == "KR" else load_sp500(), months.index)
    return [{"state": name, "months": int((state == k).sum()), "months ahead": int((months[state == k] > 0).sum()), "points a year": 1200 * float(months[state == k].mean())} for k, name in enumerate(windows.STATES)]


def power(own: pd.Series, base: pd.Series) -> dict:
    """How far the two lines stray from each other in a year, the yearly difference that would stand out from that in four cases of
    five, and how many years the difference found would need for it."""
    months = monthly(own, base)
    years, stray, found = len(months) / 12, 100 * months.std() * 12 ** .5, 1200 * months.mean()
    return {"stray": stray, "visible": 2.8 * stray / years ** .5, "years": years, "years needed": (2.8 * stray / found) ** 2 if found else np.inf}


# ── The study ────────────────────────────────────────────────────────────────

LINES = ("F1-KR", "F1-KR-low", "F2-KR", "F1-US", "F1-US-low", "F2-US", "F3-US", "F3-US-low", "F3-KR", "F3-KR-low", "F4-KR", "F4-KR-low", "F5-KR")
STRETCH = {"F3": "last close before the results to the first open after", "A2": "that evening's close to the next open"}


def examine(variant: str, events: pd.DataFrame) -> dict | None:
    """One variant against E0 and against its own lots; `ahead` is a difference of yearly growth rates, in points. None when no share
    held could ever be judged."""
    t, chosen, base = evening.baseline()
    kind, market = variant.split("-")[:2]
    e, opens = known(t, events), int(t.days.searchsorted(pd.Timestamp(START[market])))
    seen = held_and_judged(t, chosen, e, variant, opens)
    judged = seen[seen["why"] == ""]
    if judged.empty:
        return None
    start = opens - 1 if market == "US" else int(judged["row"].min())  # America from the last evening of 2016
    d = deal(chosen, e.good(), start)
    if not len(d.row):
        return None
    weights = raw(t)
    weights[d.row, d.column] = d.weights(d.good)
    own, tried = evening.run(t, weights), np.unique(d.column[d.good == 1])
    windows = {"whole": start - t.first, "2020": int(t.days.searchsorted(pd.Timestamp("2020-01-01"))) - 1 - t.first}
    rng = np.random.default_rng([manifest.plan()["seed"], list(RULES).index(f"{kind}-{market}" if kind[0] == "F" else kind[:2]), variant.count("low"), *[1] * kind.count("V")])
    goods = [*(np.where(d.column == j, 0.0, d.good) for j in tried), *(d.shuffled(rng) for _ in range(PLAN["lots"]))]
    found = tilted(t, d, goods, [*windows.values(), len(own["values"]) - 1])
    line, out = own["values"], {"variant": variant, "events": e.events, "seen": seen, "deal": d, "values": own["values"], "turnover": own["turnover"], "windows": {}}
    for k, (name, at) in enumerate(windows.items()):
        a, b, years = measure(base["values"].iloc[at:]), measure(line.iloc[at:]), by_year(line.iloc[at:], base["values"].iloc[at:])
        ahead, others = b["cagr"] - a["cagr"], 100 * ((found[:, -1] / found[:, k]) ** (YEAR / (line.index[-1] - line.index[at]).days) - 1) - a["cagr"]
        without, lots, best = others[:len(tried)], others[len(tried):], years["log"].idxmax()
        out["windows"][name] = {
            "from": line.index[at], "E0": a, "tilt": b, "ahead": ahead, "place": 100 * float((lots < ahead).mean()), "lots": np.percentile(lots, [5, 50, 90, 95]), "years": years,
            "best year": int(best), "without year": 100 * float((years["log"].sum() - years["log"][best]) / (years["span"].sum() - years["span"][best])),
            "shares": pd.Series(ahead - without, index=[t.shares[j] for j in tried]).sort_values(ascending=False), "without share": float(without.min()), "power": power(line.iloc[at:], base["values"].iloc[at:])}
    return out


def tables(found: list[dict], traded: float) -> dict[str, pd.DataFrame]:
    """What the document quotes, one table each. `traded` is E0's turnover."""
    t, chosen, _ = evening.baseline()
    names, own, spans, money = share_names(), owned(t, chosen), PLAN["sessions"], 100 * t.plan.size / 2
    decided = {market: t.days[sorted(row for mine in chosen for row in mine if t.days[row] >= pd.Timestamp(START[market]))] for market in START}
    out = {name: [] for name in ("lines", "years", "states", "coverage", "after", "before", "shares")}
    for f in found:
        v, seen, d, market = f["variant"], f["seen"], f["deal"], f["variant"].split("-")[1]
        came, line = moves(f["events"], own), f["values"]
        added = (f["turnover"] - traded) * len(line) / len(line[f["windows"]["whole"]["from"]:])  # the engine spreads it over the years before the tilt too
        pool, moved = [by_quarter(came, h)["gap"] for h in spans], np.abs(d.weights(d.good) - 1)
        for w, x in f["windows"].items():
            out["lines"].append({
                "line": v, "window": w, "from": f"{x['from']:%Y-%m-%d}", "E0 cagr": x["E0"]["cagr"], "tilt cagr": x["tilt"]["cagr"], "ahead": x["ahead"], "E0 mdd": x["E0"]["mdd"], "tilt mdd": x["tilt"]["mdd"],
                "E0 multiple": x["E0"]["multiple"], "tilt multiple": x["tilt"]["multiple"], "place": x["place"], **dict(zip(("lots 5%", "lots 50%", "lots 90%", "lots 95%"), x["lots"])),
                "without best share": x["without share"], "best share": names.get(x["shares"].index[0], x["shares"].index[0]), "without best year": x["without year"], "best year": x["best year"],
                "decisions changed": len(np.unique(d.group[t.days[d.row] >= x["from"]])), "money moved %": money * moved[t.days[d.row] >= x["from"]].sum() / (decided[market] >= x["from"]).sum(), "turnover E0": traded, "turnover added": added, "its cost": added * ROUND_TRIP,
                **x["power"], "reading": reading(x["ahead"], x["place"], x["without share"], x["without year"], pool) if w == "whole" else ""})
            out["shares"] += [{"line": v, "window": w, "share": s, "name": names.get(s, s), "points a year": gain} for s, gain in pd.concat([x["shares"].head(5), x["shares"].tail(5)]).items()]
        out["years"] += [{"line": v, "year": year, "E0": 100 * (y.E0 - 1), "tilt": 100 * (y.tilt - 1), "ahead": 100 * (y.tilt - y.E0)} for year, y in f["windows"]["whole"]["years"].iterrows()]
        since = line.iloc[line.index.get_loc(f["windows"]["whole"]["from"]):]
        out["states"] += [{"line": v, **row} for row in by_state(since, evening.baseline()[2]["values"][since.index], market)]
        out["coverage"] += covered(f, seen, d, market)
        for sample, some in (("pool", came), ("held", came[came["held"]])):
            out["after"] += [{"line": v, "shares": sample, "sessions": h, **by_quarter(some, h)} for h in spans]
            out["before"].append({"line": v, "shares": sample, "stretch": STRETCH.get(v[:2], "end of the quarter to the first open after the news"), **by_quarter(some, "before")})
        if v.startswith(("F1-US", "F2-US")):
            split = around_results(f["events"])
            out["before"] += [{"line": v, "shares": "pool", "stretch": stretch, **by_quarter(split, field)} for field, stretch in
                              (("announced", "around the 8-K: last close before it to the first after a whole session"), ("until the filing", "from there to the first open after the 10-Q or 10-K"))]
    return {name: pd.DataFrame(rows) for name, rows in out.items()}


# ── Thought of after the results were seen: explanations, not candidates ──────

def lasting(f: dict) -> tuple[Deal, list[np.ndarray]]:
    """All judged shares, and lots in which a piece of news keeps the sign it drew for as long as it counts; signs are dealt among the
    news of one calendar quarter. The lots of the manifest draw anew at every decision: they trade more, and their luck evens out
    sooner than that of news which stands for three months. These are the harder test."""
    t, rng = evening.baseline()[0], np.random.default_rng([manifest.plan()["seed"], 11, zlib.crc32(f["variant"].encode())])
    judged = f["seen"][(f["seen"]["why"] == "") & (f["seen"]["row"] >= t.days.searchsorted(f["windows"]["whole"]["from"]))].sort_values("row", kind="stable")
    column = {share: j for j, share in enumerate(t.shares)}
    d = Deal(pd.factorize(judged["row"])[0], judged["row"].to_numpy(), judged["share"].map(column).to_numpy(), judged["good"].to_numpy())
    events, at = np.unique(judged["event"], return_inverse=True)
    signs, season = f["events"]["good"].to_numpy()[events], pd.factorize(f["events"]["known"].iloc[events].dt.to_period("Q"), sort=True)[0]
    lots, places = [], np.argsort(season, kind="stable")
    for _ in range(PLAN["lots"]):
        drawn = np.empty(len(events))
        drawn[places] = signs[np.lexsort((rng.random(len(events)), season))]
        lots.append(drawn[at])
    return d, lots


def heaviest(t: evening.Table, chosen: list[dict[int, np.ndarray]], weights: np.ndarray) -> float:
    """The most of all the money that one share was ever given, in %: what the parts gave it at their latest decisions, together."""
    given, most = np.zeros((len(chosen), len(t.shares))), 0.0
    for row, part in sorted((row, part) for part, mine in enumerate(chosen) for row in mine):
        own = chosen[part][row]
        given[part] = 0
        given[part, own] = weights[row, own]
        most = max(most, given.sum(axis=0).max())
    return 100 * t.plan.size * most / len(chosen)


def harder(found: list[dict], base: pd.Series) -> list[dict]:
    """Every line beside lots that last, and the far end of the same idea: judged shares without good news get nothing, and those with it
    all of their money."""
    (t, chosen, _), out = evening.baseline(), []
    for f in found:
        (d, lots), starts = lasting(f), [f["values"].index.get_loc(x["from"]) for x in f["windows"].values()]
        for size, rest in (("double", 1.0), ("everything", NEXT_TO_NOTHING)):
            weights = raw(t)
            weights[d.row, d.column] = d.weights(d.good, rest)
            own, values = evening.run(t, weights)["values"], tilted(t, d, lots, [*starts, len(base) - 1], rest)
            for k, (window, x) in enumerate(f["windows"].items()):
                line, others = measure(own.iloc[starts[k]:]), 100 * ((values[:, -1] / values[:, k]) ** (YEAR / (base.index[-1] - x["from"]).days) - 1) - x["E0"]["cagr"]
                ahead = line["cagr"] - x["E0"]["cagr"]
                if rest == 1.0 and abs(ahead - x["ahead"]) > 1e-9:
                    raise AssertionError(f"{f['variant']}: the same news gives another line")
                out.append({"line": f["variant"], "size": size, "window": window, "E0 cagr": x["E0"]["cagr"], "cagr": line["cagr"], "ahead": ahead, "mdd": line["mdd"], "E0 multiple": x["E0"]["multiple"], "multiple": line["multiple"],
                            "place": 100 * float((others < ahead).mean()), **dict(zip(("lots 5%", "lots 50%", "lots 95%"), np.percentile(others, [5, 50, 95]))), "largest share %": heaviest(t, chosen, weights)})
    return out


def never_seen() -> list[dict]:
    """What came after Korean results in 2008 to 2015, judged as in F3-KR: whether those that disappoint fall far enough behind for
    selling them at once to be worth it. The drop rule is in the manifest, written before these years were asked for."""
    t, chosen, _ = evening.baseline()
    told = filings.korean_results("2008-01-01")
    came = moves(news("F3-KR", told[told["accepted"] < START["KR"]].reset_index(drop=True)), owned(t, chosen))
    return [{"shares": sample, "sessions": h, **by_quarter(own, h)} for sample, own in (("pool", came), ("held", came[came["held"]])) for h in PLAN["sessions"]]


def sold_at_once() -> list[dict]:
    """E0 beside the same account when it gives up a held Korean share at the first open after disappointing results. The rule, and
    when it is dropped, stand in the manifest, written before any account was reckoned. The lots, added after it, sell as many held
    shares that had results in the same calendar quarter, whatever those were."""
    (small, chosen, base), t = evening.baseline(), evening.table()
    known, rng = {share: j for j, share in enumerate(small.shares)}, np.random.default_rng([manifest.plan()["seed"], 12])
    told = news("F3-KR", filings.korean_results("2008-01-01"))
    told = told[told["good"].notna()].reset_index(drop=True)
    row, j, bad = t.days.searchsorted(told["known"]), told["share"].map({share: j for j, share in enumerate(t.shares)}).to_numpy(), (told["good"] == 0).to_numpy()
    own = owned(small, chosen)
    held = np.flatnonzero([share in known and own[r, known[share]] for share, r in zip(told["share"], row)])
    season = pd.factorize(told["known"].iloc[held].dt.to_period("Q"), sort=True)[0]

    def account(sold: np.ndarray) -> dict:
        leave = np.zeros(t.score.shape, bool)
        leave[row[sold], j[sold]] = True
        return evening.run(t, leave=leave)

    def drawn(order: np.ndarray) -> pd.Series:
        sold = bad.copy()
        sold[held[np.argsort(season, kind="stable")]] = bad[held][order]
        return account(sold)["values"]
    orders, line, out = [np.lexsort((rng.random(len(held)), season)) for _ in range(PLAN["lots"])], account(bad), []
    with ThreadPoolExecutor(THREADS) as pool:
        lots = list(pool.map(drawn, orders))
    for name, since, until in (("2008-2015", "2008-01-01", "2015-12-31"), ("2016-2026", "2016-01-01", None)):
        def span(values: pd.Series) -> pd.Series:
            return values.iloc[max(values.index.searchsorted(pd.Timestamp(since)) - 1, 0):].loc[:until]
        a, b = measure(span(base["values"])), measure(span(line["values"]))
        others = np.array([100 * ((x.iloc[-1] / x.iloc[0]) ** (YEAR / (x.index[-1] - x.index[0]).days) - 1) for x in map(span, lots)]) - a["cagr"]
        inside = told["known"].iloc[held].between(since, until or t.days[-1]).to_numpy()
        out.append({"years": name, "news of held shares": int(inside.sum()), "sold": int(bad[held][inside].sum()), "E0 cagr": a["cagr"], "cagr": b["cagr"], "ahead": b["cagr"] - a["cagr"], "E0 mdd": a["mdd"], "mdd": b["mdd"],
                    "place": 100 * float((others < b["cagr"] - a["cagr"]).mean()), **dict(zip(("lots 5%", "lots 50%", "lots 95%"), np.percentile(others, [5, 50, 95]))), "turnover added": line["turnover"] - base["turnover"]})
    return out


def needed(found: list[dict], base: pd.Series) -> list[dict]:
    """How often news must be right to be worth it. In each decision take one share with good news and one without: how often did the
    first do better until the next decision? Beside the real news stand invented ones that hand out as many doubled weights with a
    known share of truth in them."""
    t, chosen, _ = evening.baseline()
    until = {a: b for mine in chosen for a, b in itertools.pairwise([*sorted(mine), len(t.days) - 1])}
    price = pd.DataFrame(np.where(t.opened > 0, t.opened, np.nan)).bfill().shift(-1).fillna(pd.DataFrame(t.close).ffill()).to_numpy()  # the next at which a share could be bought
    out = []
    for f in found:
        d, at, rng = f["deal"], f["values"].index.get_loc(f["windows"]["whole"]["from"]), np.random.default_rng([manifest.plan()["seed"], 10, zlib.crc32(f["variant"].encode())])
        gain = price[[until[row] for row in d.row], d.column] / price[d.row, d.column]
        cuts = np.flatnonzero(np.diff(d.group)) + 1
        better = [np.greater.outer(own, own) + 0.5 * np.equal.outer(own, own) for own in np.split(gain, cuts)]
        rank = np.concatenate([(own.argsort().argsort() + 0.5) / len(own) for own in np.split(gain, cuts)])

        def right(good: np.ndarray) -> float:
            return 100 * float(np.mean([g @ b @ (1 - g) / (g.sum() * (len(g) - g.sum())) for g, b in zip(np.split(good, cuts), better)]))
        out.append({"line": f["variant"], "news": "real", "right %": right(d.good), "ahead": f["windows"]["whole"]["ahead"]})
        for noise in (0.0, 0.5, 1.0, 2.0, 4.0):
            goods = [d.best(rank + noise * rng.standard_normal(len(rank))) for _ in range(100 if noise else 1)]
            values = tilted(t, d, goods, [at, len(base) - 1])
            grown = 100 * ((values[:, 1] / values[:, 0]) ** (YEAR / (base.index[-1] - base.index[at]).days) - 1)
            out.append({"line": f["variant"], "news": f"invented, noise {noise:g}", "right %": np.mean([right(good) for good in goods]), "ahead": float(np.median(grown)) - f["windows"]["whole"]["E0"]["cagr"]})
    return out


def covered(f: dict, seen: pd.DataFrame, d: Deal, market: str) -> list[dict]:
    """Year by year: shares of this market held at decisions, how many could be judged and why the rest could not."""
    t, chosen, _ = evening.baseline()
    issuer = {s: filings.ciks()[s][0] if market == "US" and s in filings.ciks() else s for s in seen["share"].unique()}
    changed = pd.Series(t.days[d.row].year, dtype=int).groupby(d.group).first()
    decided = pd.Series([t.days[row].year for mine in chosen for row in mine if row >= t.days.searchsorted(pd.Timestamp(START[market]))])
    out = []
    for year, y in [*seen.groupby("year"), ("all", seen)]:
        judged, all_years = y[y["why"] == ""], year == "all"
        decisions = len(decided) if all_years else int((decided == year).sum())
        out.append({"line": f["variant"], "year": year, "decisions": decisions, "held": len(y), "judged": len(judged), "judged %": 100 * len(judged) / len(y), "good": int(judged["good"].sum()),
                    "news": len({(issuer[s], f["events"]["end"].iat[e]) for s, e in zip(judged["share"], judged["event"])}), "decisions changed": len(changed) if all_years else int((changed == year).sum()),
                    "money judged %": 100 * len(judged) * t.plan.size / decisions, **y.loc[y["why"] != "", "why"].value_counts()})
    return out


def three_numbers(result: dict[str, pd.DataFrame]) -> dict[str, float]:
    """F3-KR by the three numbers on which it was to be dropped, written before its data were asked for (manifest.toml): the lead over
    E0, how many of 1,000 lasting lots it beats, and what good news was worth 21 sessions later among held shares."""
    def one(table: str, **where) -> pd.Series:
        t = result[table]
        return t[np.logical_and.reduce([t[k] == v for k, v in {"line": "F3-KR", **where}.items()])].iloc[0]
    return {"ahead": float(one("lines", window="whole")["ahead"]), "lots": 10 * float(one("later_lots", window="whole", size="double")["place"]), "after": float(one("after", shares="held", sessions=21)["gap"])}


def dropped(ahead: float, lots: float, after: float) -> list[str]:
    return [why for why, so in ((f"비교 대상보다 연 {-ahead:.2f}%p 뒤짐", ahead <= 0), (f"더 엄격한 1,000번 중 {lots:.0f}번만 이김", lots < 900), (f"보유 종목의 21거래일 뒤 차이가 {after:+.2f}%p", after <= 0)) if so]


def share_names() -> dict[str, str]:
    """As the site calls them."""
    from verdict.site.page import load
    from verdict.site.reports import share_names as known_names
    return {f"{market}_{ticker}": name for (market, ticker), name in known_names(load(lake.GOLD_MARKET_RS), load(lake.GOLD_REPORT_DATASET)["records"]).items()}


def asked(files: list[str]) -> dict[str, pd.DataFrame]:
    """The news of every line: the filings, and forecasts where somebody has them."""
    out = {v: news(v) for v in LINES if v[:5] not in LISTED or filings.LISTS.exists()}
    if files:
        from verdict.research import earnings
        t, chosen, _ = evening.baseline()
        held: dict[pd.Timestamp, set[str]] = {}
        for mine in chosen:
            for row, own in mine.items():
                if t.days[row] >= pd.Timestamp(START["KR"]):
                    held.setdefault(t.days[row], set()).update(t.shares[j] for j in own if not t.american[j])
        for name, table in earnings.events(files, held).items():
            usable = table["share"].isin(set(whole().shares)) & (table["known"] <= whole().days[-1])
            print(f"{name}: {len(table)}건 가운데 {int((~usable).sum())}건은 살 수 있는 종목 목록에 없거나 자료가 끝난 뒤의 것")
            table = table[usable].reset_index(drop=True)
            out |= {name: table[COLUMNS]} if name.startswith("A2") else {name: require_high(table, False), f"{name}-low": require_high(table, True)}
    return out


def main(argv: list[str]) -> int:
    proof = evening.proof()
    if not all(proof.values()):
        raise SystemExit(f"without the move the published backtest does not come out again: {proof}")
    found, (t, _, base) = [f for v, own in asked(argv).items() if (f := examine(v, own))], evening.baseline()
    result, paths = tables(found, base["turnover"]) | evening.beside(), []
    result |= {"later_lots": pd.DataFrame(harder(found, base["values"])), "later_needed": pd.DataFrame(needed([f for f in found if "low" not in f["variant"]], base["values"]))}
    if filings.LISTS.exists():
        result |= {"later_2008_2015": pd.DataFrame(never_seen()), "later_sold": pd.DataFrame(sold_at_once())}
    FOLDER.mkdir(parents=True, exist_ok=True)
    for name, table in result.items():
        paths.append(FOLDER / f"{name}.csv")
        table.round(4).to_csv(paths[-1], index=False, encoding="utf-8-sig")
    whole_window = result["coverage"][result["coverage"]["year"] == "all"].set_index("line")
    counts = {f["variant"]: {k: int(whole_window.at[f["variant"], k]) for k in ("held", "judged", "news", "decisions changed")} for f in found}
    paths += evening.save("evening", base["values"], base["turnover"], {"shares ever held": len(t.shares), "decisions": sum(int(ends[t.first:].sum()) for ends in t.ends)})
    for f in found:
        paths += evening.save(f"tilt_{f['variant']}", f["values"], f["turnover"], counts[f["variant"]])
    manifest.record("earnings", paths, {"proof": proof, **counts}, ["later_*.csv: thought of after the results were seen, no part of the reading"])
    print(result["lines"][["line", "window", "from", "E0 cagr", "tilt cagr", "ahead", "tilt mdd", "place", "decisions changed", "without best share", "without best year", "visible", "reading"]].round(2).to_string(index=False))
    if "F3-KR" in counts:
        numbers = three_numbers(result)
        print(f"\nF3-KR, 미리 정한 세 기준: 앞선 폭 연 {numbers['ahead']:+.2f}%p, 더 엄격한 1,000번 중 {numbers['lots']:.0f}번, 보유 종목의 21거래일 뒤 차이 {numbers['after']:+.2f}%p"
              f"\n  {'버린다: ' + ', '.join(why) if (why := dropped(**numbers)) else '셋 다 넘겼다'}")
    else:
        print(f"\n{', '.join(LISTED)}: 공시 목록이 없어 건너뜀. OpenDART 인증키를 .env의 DART_API_KEY에 적고 `uv run va research fetch`")
    print(f"\n표 {len(result)}개: {lake.rel(FOLDER)}")
    return 0
