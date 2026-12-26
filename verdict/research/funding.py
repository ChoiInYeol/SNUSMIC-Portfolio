"""The strategy and the Nasdaq 100 on borrowed money: what is left after the cost of borrowing, by rate, by way and after a fall.

    uv run va research funding               # on the published line, and by the factory from 2008
    uv run va research funding --curve NAME  # on a line the earnings study saved (cache/research/curves/NAME.csv)

There is one account (`_account`). It holds parts worth won and a balance: below nothing it is a loan, above it idle cash.
From one month's last close to the next the units stay as they are and the balance grows by its rate for every night that passed;
then the parts are traded back to their weights, at a fee on all that is bought and sold. A loan in dollars is worth what the dollars
cost that day. A part held by futures is not paid for: at each close its gain over what futures cost goes to the balance. A fund that
borrows for its holders is a part like any other.
"""
from __future__ import annotations

import argparse
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from numba import njit
from scipy.optimize import brentq

from verdict.research import curve, manifest, rates

P, AS_OF, OUT = manifest.plan()["funding"], manifest.plan()["as_of"], manifest.OUT / "funding"
LEVERED = {name: tuple(w) for name, w in (P["portfolios"] | P["stress_only"]).items() if sum(w) > 1}
ALL = {name: tuple(w) for name, w in (P["portfolios"] | P["stress_only"]).items()}
WAIT, LESS = 2, 0.03     # the plan's forced sale: sessions after the shortfall, and how far under that close
CALLS = (1.4, 1.7)       # least assets for each won of the loan
ABROAD = 0.51            # of the strategy's money, on average: American shares and the all-weather funds (the earlier study)
SPARE = 0.10             # of the money, in cash beside futures: their margin (7.8% of the contracts at a Korean broker, 2026-12-07) and a bad day
POINT = {"나노": 0.2, "마이크로": 2.0}  # dollars for a point of the index: the two smallest Nasdaq 100 futures of the CME


@njit(cache=True)
def settle(held, want, worth, fee):
    """What is left of `worth` once `want` of what is left stands in each part, and how much was bought and sold for it."""
    left = moved = 0.0
    before = worth
    for _ in range(20):
        moved = 0.0
        for k in range(len(held)):
            moved += abs(want[k] * before - held[k])
        left = worth - fee * moved
        if abs(left - before) <= 1e-15 * worth:
            break
        before = left
    return left, moved


@njit(cache=True)
def _account(grow, paid, want, nights, own, carry, dollar, trade, fee, call):
    """Close by close. grow: each part since the close before. nights: the balance's interest for the nights between, own: its currency in
    won since then. carry, dollar: the same for the parts held by futures. A shortfall under `call` ends in the broker's sale unless the month's
    own trade comes before it; on the same day the broker is first, for he sells in the morning, and the loan waits for the next month's end."""
    days, parts = grow.shape
    worth, sold, held = np.ones(days), np.zeros(days, np.bool_), want.copy()
    idle = 1.0
    for k in range(parts):
        idle -= want[k] * paid[k]
    cash, interest, traded, least, where, due, broke = idle, 0.0, 0.0, np.inf, -1, -1, -1
    for t in range(1, days):
        assets = contracts = gain = 0.0
        for k in range(parts):
            before, held[k] = held[k], held[k] * grow[t, k]
            if paid[k]:
                assets += held[k]
            else:
                contracts += held[k]
                gain += before * (grow[t, k] - dollar[t] * (1 + carry[t]))
                interest += before * dollar[t] * carry[t]
        cost = cash * own[t] * nights[t]
        interest -= cost
        cash = cash * own[t] + cost + gain
        value = assets + cash
        cover = cash / contracts if contracts > 0 else assets / -cash if cash < -1e-12 else np.inf
        if cover < least:
            least, where = cover, t
        if value > 0 and t == due:
            net = (1 - LESS) * (1 - fee)
            part = min(1.0, -cash / (assets * net))
            cash += part * assets * net
            traded += part * assets / value
            for k in range(parts):
                held[k] *= 1 - part
            value, sold[t], due = (1 - part) * assets + cash, True, -1
        elif value > 0 and trade[t]:
            value, moved = settle(held, want, value, fee)
            traded += moved / value
            for k in range(parts):
                held[k] = want[k] * value
            cash, due = idle * value, -1
        elif due < 0 and contracts == 0 and cover < call:
            due = t + WAIT
        if value <= 0:  # all is sold and a debt remains
            held[:], cash = 0.0, value
            broke = t if broke < 0 else broke
        worth[t] = max(value, 0.0)
    return worth, interest, traded, least, where, sold, broke, held, cash


@dataclass(frozen=True)
class Held:
    equity: pd.Series                  # by day, 1 on the first
    interest: float                    # paid in total, as a part of the starting money; below nothing: received
    turnover: float                    # % of the money a year, purchases and sales halved
    cover: float                       # the least assets for each won of the loan at a close; with futures, cash for each won of contracts
    cover_day: pd.Timestamp | None
    sold: tuple[pd.Timestamp, ...]     # the broker's sales
    broke: pd.Timestamp | None         # the first close at which nothing was left


def nights(days: pd.DatetimeIndex, rate: float | pd.Series) -> np.ndarray:
    """Interest since the day before, as a part of the sum: actual days / 365, at the rate that stood on that day before."""
    by_day = np.full(len(days), float(rate)) if np.isscalar(rate) else rate.reindex(days).to_numpy(float)
    return np.diff(days, prepend=days[:1]) / np.timedelta64(1, "D") / 365 * np.append(0.0, by_day[:-1])


def hold(parts: pd.DataFrame, weights, rate: float | pd.Series, fee: float = 0.001, late: int = 0, *, dollar: pd.Series | None = None,
         futures: tuple[str, float | pd.Series] | None = None, call: float = 0.0) -> Held:
    """One won in `parts` (daily values in won) at `weights`, set again at each month's last close or `late` sessions after it. What the
    weights lack or exceed 1 by is a balance at `rate` a year (0.08; or by day, for the nights after it), actual days / 365.

    Nothing is charged on the first day or the last, so all in one part is that part. dollar: won for a dollar by day; the loan is then
    in dollars. futures: the part that is not paid for, and the yearly cost of money inside the futures. call: see _account."""
    days, level = parts.index, parts.to_numpy(float)
    since, still = lambda v: np.append(1.0, v[1:] / v[:-1]), np.ones(len(days))
    won = still if dollar is None else since(dollar.reindex(days).to_numpy(float))
    month = days.year * 12 + days.month
    ends, trade = np.flatnonzero(month[1:] != month[:-1]) + late, np.zeros(len(days), bool)
    trade[ends[ends < len(days)]] = True
    paid = np.array([futures is None or name != futures[0] for name in parts.columns])
    asked = [np.column_stack([since(v) for v in level.T]), nights(days, rate), won, nights(days, futures[1]) if futures else still * 0]
    if not all(np.isfinite(a).all() for a in asked):
        raise ValueError("a value, a rate or the dollar is missing on some day")
    worth, interest, traded, least, where, sold, broke, _, _ = _account(asked[0], paid, np.array(weights, float), asked[1], still if futures else won, asked[3], won, trade, fee, call)
    return Held(pd.Series(worth, days), float(interest), float(50 * traded / ((days[-1] - days[0]).days / curve.YEAR)), float(least), days[where] if where >= 0 else None,
                tuple(days[sold]), days[broke] if broke >= 0 else None)


# ── What an account can be made of ──────────────────────────────────────────

def multiplied(index: pd.Series, won: pd.Series, times: int, money: float | pd.Series) -> pd.Series:
    """In won, 1 on the first day: each day `times` what the index did in dollars, less the money in between and a fund's fee. index: in won."""
    days = index.index
    fund = (1 + times * (index / won).pct_change().fillna(0.0) - (times - 1) * nights(days, money) - nights(days, rates.FUND_FEE)).cumprod() * won
    return fund / fund.iloc[0]


def beside(line: pd.Series, index: pd.Series | None = None) -> pd.DataFrame:
    """By the line's days, in won and 1 on the first: the line, the Nasdaq 100 (QQQ unless given), the funds as they paid, a daily twofold and
    threefold reckoned from QQQ; and won for a dollar."""
    days, closes = line.index, rates.closes()
    won, money = rates.on(days, rates.usdkrw()), rates.loans(days)["futures"]
    own = pd.DataFrame({name: rates.on(days, closes[name].dropna()) * won for name in ("QQQ", "QLD", "TQQQ")})
    own = own.assign(dual=line, ndx=own["QQQ"] if index is None else index, twice=multiplied(own["QQQ"], won, 2, money), thrice=multiplied(own["QQQ"], won, 3, money))
    return (own / own.bfill().iloc[0]).assign(won=won)


def published() -> pd.DataFrame:
    lines = curve.published(AS_OF)
    return beside(lines["dual"].values, lines["ndx"].values)


def since_2008() -> pd.DataFrame:
    """The followed rule on the stored prices from 2008. It is not what a reader could have had: American shares are in it only from 2017,
    109 of their 745 members have no prices, and whoever wrote the rule had seen these years."""
    from verdict.factory import panel, spec, study
    path, p = curve.FOLDER / "dual_2008.csv", panel.load("POOL")
    if not path.exists() or curve.load("dual_2008").coverage.get("panel") != p.id:
        with rates.as_stored():
            run = study.run(spec.load("dual-momentum").plan())
        values = pd.Series(run["values"], p.days[p.first:])[:AS_OF]
        curve.save(curve.Curve("dual_2008", values / values.iloc[0], "as dual", "as dual", "as dual", curve.published(AS_OF)["dual"].costs, run["turnover"], AS_OF, coverage={"panel": p.id}))
    return beside(curve.load("dual_2008").values)


def slowed(parts: pd.DataFrame, yearly: float) -> pd.DataFrame:
    """Every part held back alike: so much a year off the logarithm of its growth, by the days that passed."""
    return parts.mul(np.exp(-yearly * np.asarray((parts.index - parts.index[0]).days) / curve.YEAR), axis=0)


# ── Tables ──────────────────────────────────────────────────────────────────

PAIR = ["dual", "ndx"]
STAND_IN = {"QQQ": "ndx", "QLD": "twice", "TQQQ": "thrice"}


def paying(parts: pd.DataFrame) -> dict[str, dict]:
    """The rates of the plan as hold() takes them: four fixed ones and two that move, the last a loan in dollars."""
    moving = rates.loans(parts.index)
    return {f"{r:g}": {"rate": r / 100} for r in P["fixed"]} | {"won": {"rate": moving["won"]}, "dollar": {"rate": moving["dollar"], "dollar": parts["won"]}}


def row(held: Held, values: pd.Series | None = None) -> dict:
    values = held.equity if values is None else values
    did = curve.measure(values) if held.broke is None else {"multiple": 0.0, "cagr": -100.0, "mdd": -100.0}
    return {**did, "interest": held.interest, "turnover": held.turnover, "cover": held.cover, "cover_day": held.cover_day, "forced_sales": len(held.sold), "broke": held.broke}


def reconcile(parts: pd.DataFrame) -> pd.DataFrame:
    """The seven lines that were known before, reckoned anew. A difference is a fault to be found, never something to adjust."""
    rows = []
    for name, cagr, mdd in re.findall(r"(\w+) ([\d.]+)/(-[\d.]+)", manifest.plan()["prior"]["reconcile"]):
        now = curve.measure(hold(parts[PAIR], ALL[name], 0.08).equity)
        rows.append({"portfolio": name, "cagr": now["cagr"], "known_cagr": float(cagr), "mdd": now["mdd"], "known_mdd": float(mdd)})
    table = pd.DataFrame(rows)
    if len(table) != 7 or max((table["cagr"] - table["known_cagr"]).abs().max(), (table["mdd"] - table["known_mdd"]).abs().max()) > 0.05:
        raise SystemExit(f"알려진 일곱 줄과 0.05%p 넘게 다릅니다. 자료나 계산을 먼저 확인하세요\n{table.to_string()}")
    return table


def grid(parts: pd.DataFrame) -> pd.DataFrame:
    """Every portfolio at every rate, both fees, at the month's last close and a session later."""
    rows = []
    for name, weights in ALL.items():
        for paid, how in paying(parts).items() if sum(weights) > 1 else [("", {"rate": 0.0})]:
            for fee in P["fees"]:
                for late in P["late"]:
                    rows.append({"portfolio": name, "rate": paid, "fee": fee, "late": late, **row(hold(parts[PAIR], weights, fee=fee / 100, late=late, **how))})
    return pd.DataFrame(rows)


def periods(parts: pd.DataFrame) -> pd.DataFrame:
    """The parts of the published years the plan names, cut from the whole path."""
    rows = []
    for name, weights in ALL.items():
        for paid, how in paying(parts).items() if sum(weights) > 1 else [("", {"rate": 0.0})]:
            held = hold(parts[PAIR], weights, **how)
            for start, end in (p.split("..") for p in P["periods"] if re.fullmatch(r"[\d-]+\.\.[\d-]+", p)):
                rows.append({"portfolio": name, "rate": paid, "from": start, "to": end, **row(held, held.equity[start:end])})
    return pd.DataFrame(rows)


def years(parts: pd.DataFrame) -> pd.DataFrame:
    """% in each calendar year, at 8%."""
    lines = {name: hold(parts[PAIR], weights, 0.08).equity for name, weights in ALL.items()}
    ends = pd.DataFrame(lines).groupby(parts.index.year).last()
    return (100 * (ends / ends.shift().fillna(1.0) - 1)).rename_axis("year").reset_index()


def plain(weights) -> tuple:
    """The same mix without a loan."""
    return tuple(w / sum(weights) for w in weights)


def windows(parts: pd.DataFrame, months: int = 36) -> pd.DataFrame:
    """Every span of so many months from one month's end: did the loan help, and by how much a year? The spans overlap: there are far fewer
    independent ones than rows."""
    days = parts.index
    ends = np.append(0, np.flatnonzero(np.diff(days.year * 12 + days.month)))
    rows = []
    for name, weights in LEVERED.items():
        without = hold(parts[PAIR], plain(weights), 0.0).equity.to_numpy()[ends]
        for paid, how in paying(parts).items():
            with_loan = hold(parts[PAIR], weights, **how).equity.to_numpy()[ends]
            a, b = (100 * ((v[months:] / v[:-months]) ** (12 / months) - 1) for v in (with_loan, without))
            low, high = int((a - b).argmin()), int((a - b).argmax())
            rows.append({"portfolio": name, "rate": paid, "windows": len(a), "helped": 100 * float((a > b).mean()), "median_gain": float(np.median(a - b)),
                         "worst_gain": float((a - b)[low]), "worst_from": days[ends[low]], "best_gain": float((a - b)[high]), "best_from": days[ends[high]],
                         "worst_growth": float(a.min()), "worst_growth_without": float(b.min()), "lost_money": 100 * float((a < 0).mean()), "lost_money_without": 100 * float((b < 0).mean())})
    return pd.DataFrame(rows)


def ways(parts: pd.DataFrame) -> pd.DataFrame:
    """The same exposure in every way a person might get it. cost: points a year less than with a loan that costs nothing, in the currency the way
    borrows in. currency: points a year that owing dollars, or owning fewer, took off beside a free loan in won. like_a_loan_at: the fixed rate, % a
    year, at which a loan in won would have left as much."""
    moving, rows = rates.loans(parts.index), []
    for name, weights in LEVERED.items():
        dual, ndx = weights
        debt, pair = dual + ndx - 1, parts[PAIR]
        free = hold(pair, weights, 0.0)
        abroad = hold(pair, weights, 0.0, dollar=parts["won"])
        found = [("won loan 8%", hold(pair, weights, 0.08), free, ndx), ("won loan 9.4%", hold(pair, weights, 0.094), free, ndx), ("won loan, base + 6.6", hold(pair, weights, moving["won"]), free, ndx),
                 ("dollar loan", hold(pair, weights, moving["dollar"], dollar=parts["won"]), abroad, ndx - debt)]
        if ndx and dual < 1:  # futures need cash beside them
            found.append(("futures", hold(pair, weights, rates.IDLE, dollar=parts["won"], futures=("ndx", moving["futures"])), hold(pair, weights, 0.0, dollar=parts["won"], futures=("ndx", 0.0)), 0.0))
            three, some = parts[["dual", "QQQ", "ndx"]], (dual, 1 - dual - SPARE, debt + SPARE)  # added after the first tables were seen
            found.append(("QQQ + futures", hold(three, some, rates.IDLE, dollar=parts["won"], futures=("ndx", moving["futures"])), hold(three, some, 0.0, dollar=parts["won"], futures=("ndx", 0.0)), some[1]))
        if name in P["no_loan"]:
            real, stand_in = ({names.get(k, k): w for k, w in P["no_loan"][name].items() if k != "cash"} for names in ({"QQQ": "ndx"}, STAND_IN))  # cash is the balance
            dollars = sum(w for k, w in real.items() if k != "dual")
            if parts[list(real)].notna().all().all():
                found.append((" + ".join(k for k in P["no_loan"][name] if k not in ("dual", "cash")), hold(parts[list(real)], list(real.values()), rates.IDLE), abroad, dollars))
            found.append(("the same, reckoned", hold(parts[list(stand_in)], list(stand_in.values()), rates.IDLE), abroad, dollars))
        for way, held, ideal, dollars in found:
            cagr, same, best = (curve.measure(h.equity)["cagr"] for h in (held, ideal, free))
            alike = crossing(lambda r: float(hold(pair, weights, r).equity.iloc[-1] - held.equity.iloc[-1]), -0.1, 0.4)
            rows.append({"portfolio": name, "way": way, **row(held), "like_a_loan_at": None if alike is None else 100 * alike, "cost": same - cagr, "currency": best - same, "dollars": 100 * dollars, "dollars_with_the_strategys_own": 100 * (dollars + ABROAD * dual)})
    return pd.DataFrame(rows)


def funds(parts: pd.DataFrame) -> pd.DataFrame:
    """The daily funds as they paid beside a daily multiple reckoned from QQQ less the futures' rate and the fee, in dollars, % a year."""
    rows = []
    for real, stand_in, times in (("QLD", "twice", 2), ("TQQQ", "thrice", 3)):
        own = parts[["ndx", real, stand_in]].div(parts["won"], axis=0).dropna()
        one, paid, reckoned = (curve.measure(own[c]) for c in own)
        rows.append({"fund": real, "from": own.index[0], "qqq": one["cagr"], "paid": paid["cagr"], "reckoned": reckoned["cagr"], "difference": paid["cagr"] - reckoned["cagr"],
                     "days_correlation": float(own[real].pct_change().corr(own[stand_in].pct_change())), "mdd": paid["mdd"], "reckoned_mdd": reckoned["mdd"], "qqq_mdd": one["mdd"]})
    return pd.DataFrame(rows)


def today(day: pd.DatetimeIndex) -> pd.DataFrame:
    """What each way costs a year at the last day's rates, in % of the investor's own money, before the daily funds' compounding."""
    now, rows = rates.loans(day).iloc[-1], []
    inside = now["futures"]
    for name, (dual, ndx) in LEVERED.items():
        debt = dual + ndx - 1
        own = {f"won loan {r:g}%": debt * r / 100 for r in P["fixed"]} | {"won loan, base + 6.6": debt * now["won"], "dollar loan": debt * now["dollar"]}
        if ndx and dual < 1:
            own |= {"futures": ndx * inside - (1 - dual) * rates.IDLE, "QQQ + futures": (debt + SPARE) * inside - SPARE * rates.IDLE}
        if name in P["no_loan"]:
            w = P["no_loan"][name]
            own["funds"] = sum(w.get(k, 0) * ((times - 1) * inside + rates.FUND_FEE) for k, times in (("QLD", 2), ("TQQQ", 3))) - w.get("cash", 0) * rates.IDLE
        rows += [{"portfolio": name, "way": way, "cost": 100 * cost} for way, cost in own.items()]
    return pd.DataFrame(rows)


def contracts(accounts=(30, 100, 300, 1000)) -> pd.DataFrame:
    """Whole futures contracts in accounts of so many million won, at the last day's index and dollar."""
    with rates.as_stored():
        index = float(rates.indices.load_nasdaq100()[:AS_OF].iloc[-1])
    won, rows = float(rates.usdkrw()[:AS_OF].iloc[-1]), []
    for size, point in POINT.items():
        one = index * point * won / 1e6
        for name, (dual, ndx) in LEVERED.items():
            if ndx and dual < 1:
                rows += [{"contract": size, "one_million_won": one, "portfolio": name, "way": way, "account": a, "wanted": a * part, "contracts": round(a * part / one), "held": round(a * part / one) * one}
                         for way, part in (("futures", ndx), ("QQQ + futures", dual + ndx - 1 + SPARE)) for a in accounts]
    return pd.DataFrame(rows)


def margins(parts: pd.DataFrame) -> pd.DataFrame:
    """Forced sales at a least cover of 140% and 170%, on closes. room: how much further everything had to fall within the day of least cover to break
    it, which daily closes cannot rule out. from_even: the fall that breaks it right after a month's trade."""
    rows = []
    for name, weights in LEVERED.items():
        for paid, how in paying(parts).items():
            for call in CALLS:
                held, size = hold(parts[PAIR], weights, call=call, **how), sum(weights)
                rows.append({"portfolio": name, "rate": paid, "call": 100 * call, **row(held), "days_sold": " ".join(f"{d:%Y-%m-%d}" for d in held.sold),
                             "room": 100 * (1 - call / held.cover), "from_even": 100 * (1 - call * (size - 1) / size), "nothing_left_from_even": 100 / size})
    return pd.DataFrame(rows)


def shocks(parts: pd.DataFrame, paid: str = "8") -> pd.DataFrame:
    """All parts fall at once by so much more, on the day the loan was covered least; and 3 points more on the rate throughout."""
    how, rows = paying(parts)[paid], []
    for name, weights in LEVERED.items():
        before = hold(parts[PAIR], weights, **how)
        for call in CALLS:
            for fall in P["shocks"]["fall"]:
                hit = parts[PAIR].mul(np.where(parts.index >= before.cover_day, 1 - fall / 100, 1.0), axis=0)
                rows.append({"portfolio": name, "call": 100 * call, "shock": f"-{fall}%", "day": before.cover_day, "cover_before": 100 * before.cover, **row(hold(hit, weights, call=call, **how)),
                             "without_a_loan": curve.measure(hold(hit, plain(weights), 0.0).equity)["cagr"]})
        dearer = hold(parts[PAIR], weights, how["rate"] + P["shocks"]["rate"] / 100, call=CALLS[0])
        rows.append({"portfolio": name, "call": 100 * CALLS[0], "shock": "+3 points", **row(dearer), "without_a_loan": curve.measure(hold(parts[PAIR], plain(weights), 0.0).equity)["cagr"]})
    return pd.DataFrame(rows)


def crossing(f, low: float, high: float) -> float | None:
    """Where f is nothing between the two; None when it has the same sign at both, for then no such place was found."""
    ends = f(low), f(high)
    return float(brentq(f, low, high, xtol=1e-12)) if ends[0] * ends[1] < 0 else None


def break_even(parts: pd.DataFrame) -> pd.DataFrame:
    """The rate (0 to 40%) at which the end is that of the same mix without a loan, and, for a given rate, the mix's yearly growth without a loan at which
    the loan adds nothing: both parts slowed (or helped, up to 30 points in logarithms) alike. None: nowhere in that range."""
    rows, pair = [], parts[PAIR]

    def last(p, weights, rate) -> float:
        return float(hold(p, weights, rate).equity.iloc[-1])
    for name, weights in LEVERED.items():
        beside = {"the same mix": plain(weights)} | ({"the strategy alone": (1.0, 0.0)} if name == "D100N50" else {}) | ({"the Nasdaq 100 alone": (0.0, 1.0)} if name == "D50N100" else {})
        for other, without in beside.items():
            rows.append({"portfolio": name, "against": other, "rate": None, "answer": "rate", "value": (lambda r: None if r is None else 100 * r)(
                crossing(lambda r: last(pair, weights, r) - last(pair, without, 0.0), 0.0, 0.4))})
        for rate in P["fixed"]:
            off = crossing(lambda g: last(slowed(pair, g), weights, rate / 100) - last(slowed(pair, g), plain(weights), 0.0), -0.3, 0.3)
            rows.append({"portfolio": name, "against": "the same mix", "rate": rate, "answer": "growth", "value": None if off is None else curve.measure(hold(slowed(pair, off), plain(weights), 0.0).equity)["cagr"]})
    return pd.DataFrame(rows)


def main(argv: list[str]) -> int:
    ask = argparse.ArgumentParser(prog="va research funding", description="빌린 돈으로 지금 전략과 나스닥 100을 더 사면 이자를 내고 얼마가 남는지")
    ask.add_argument("--curve", default="dual", help="쓸 전략의 이름. 기본은 사이트에 있는 지금 전략")
    name = ask.parse_args(argv).curve
    check = reconcile(published())
    lines = {"2020": published(), "2008": since_2008()} if name == "dual" else {name: beside(curve.load(name).values)}
    tables = {"reconcile": check, "quotes": pd.DataFrame(rates.QUOTES, columns=["who", "what", "from", "to", "as_of", "page"]), "contracts": contracts(), "today": today(next(iter(lines.values())).index)}
    for table in (grid, windows, ways, funds, margins, shocks, break_even, years):
        tables[table.__name__] = pd.concat([table(parts).assign(since=since) for since, parts in lines.items()], ignore_index=True)
    if name == "dual":
        tables["periods"] = periods(lines["2020"])
        late = lines["2008"][lines["2008"]["TQQQ"].first_valid_index():]
        tables["ways_2010"] = ways(late.div(late.iloc[0]).assign(won=late["won"]))
    folder = OUT if name == "dual" else OUT / name
    folder.mkdir(parents=True, exist_ok=True)
    for table, found in tables.items():
        found.to_csv(folder / f"{table}.csv", index=False, float_format="%.6f", encoding="utf-8-sig", lineterminator="\n")
    manifest.record("funding" if name == "dual" else f"funding_{name}", [folder / f"{t}.csv" for t in tables], {since: {"from": f"{p.index[0]:%Y-%m-%d}", "to": f"{p.index[-1]:%Y-%m-%d}", "days": len(p)} for since, p in lines.items()},
                    ["closes only: what happened within a day is not known", "before tax", "2008-2019: the rule run by the factory, American shares only from 2017, 109 of 745 members without prices"])
    show(tables, folder)
    return 0


def show(tables: dict[str, pd.DataFrame], folder: Path) -> None:
    """The first history, at the costs of the plan."""
    grid = tables["grid"]
    first = grid[(grid["since"] == grid["since"].iloc[0]) & (grid["fee"] == P["fees"][0]) & (grid["late"] == 0)]
    print("앞 글자 D는 지금 전략, N은 나스닥 100, M은 둘을 반씩. 뒤 숫자는 내 돈 대비 산 금액(%)\n")
    print(f"{'조합':<9}{'금리':>8}{'연 수익률':>9}{'MDD':>8}{'최악의 1년':>9}{'이자(원금 대비)':>12}{'담보비율 최저':>10}")
    for r in first.itertuples():
        print(f"{r.portfolio:<9}{r.rate or '-':>8}{r.cagr:>11.2f}%{r.mdd:>8.1f}%{r.worst_year:>10.1f}%{100 * r.interest:>13.0f}%{'' if np.isinf(r.cover) else f'{100 * r.cover:>12.0f}%'}")
    print(f"\n표 {len(tables)}개: {manifest.lake.rel(folder)}")
