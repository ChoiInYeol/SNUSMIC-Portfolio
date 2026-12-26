"""The followed strategy as an evening in Seoul knows it: at 19:00, on Korean closes of that day and American ones of the night before.

The published line takes both closes of one date, which are known together only the next morning. Here every American column is moved
one row down, so that each row holds what is known that evening, and the unchanged engine does the rest: an order decided on a row is
filled at the next one, which is Seoul's next open and New York's open of the same night. Without the move the same code must give
the published numbers to the last digit (`proof`).

    table(moved)            scores, prices and rebalancing days, as the engine reads them
    run(table, raw)         daily values; `raw` are weights inside the shares held, none for equal ones
    account(table, part)    one part of the money told again in plain Python, with the shares it chose
    cut(table, chosen)      the same strategy on the few hundred shares it ever chose: a run takes a fraction of the time
"""
from __future__ import annotations

import functools
import itertools
import json
from collections.abc import Callable
from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

from verdict import lake
from verdict.backtest import costs
from verdict.factory import live, spec, study
from verdict.factory import panel as panels
from verdict.factory.engine import WAIT, engine
from verdict.research import curve

VALUED = "19:00 in Seoul: the closes of that day in Seoul and of the night before in New York, at the dollar's rate of that night"
TRADED = "the next open in Seoul, that night's open in New York"
BASIS = "shares without dividends, the all-weather funds with them"
PAID = ("buy 0.1%", "sell 0.1% and 0.2% tax", "funds 0.1% each way")


@dataclass(frozen=True)
class Table:
    days: pd.DatetimeIndex
    shares: list[str]
    american: np.ndarray            # columns
    score: np.ndarray               # NaN: may not be held
    opened: np.ndarray              # in won
    close: np.ndarray
    dead: np.ndarray
    parked: np.ndarray
    ends: tuple[np.ndarray, ...]    # for each part of the money, the rows that decide
    first: int
    plan: spec.Plan
    whole: bool = True              # every share that may be bought is in it


def down(x: np.ndarray, american: np.ndarray) -> np.ndarray:
    """American columns one row later: what a row says of New York is the night before."""
    out = np.array(x)
    out[1:, american], out[0, american] = x[:-1, american], False if x.dtype == bool else np.nan
    return out


@functools.cache
def table(moved: bool = True) -> Table:
    plan = spec.load(live.FOLLOWED).plan()
    if plan.market or plan.when or plan.trail or plan.stop or plan.longest or plan.weight or plan.refill or plan.cooldown or not plan.reweight:
        raise spec.SpecError("the followed strategy has rules this module does not know")
    p, f = panels.load(plan.universe), study.formulas(plan.universe)
    ok = np.asarray(p.member)
    for test in plan.filters:
        ok = ok & f.test(test)
    score = np.where(ok, np.broadcast_to(f(plan.score), ok.shape), np.nan)
    american = np.array([share.startswith("US_") for share in p.shares])
    arrays = [score, np.asarray(p.trade_open), np.asarray(p.trade_close), np.asarray(p.dead)]
    score, opened, close, dead = (down(x, american) for x in arrays) if moved else arrays
    return Table(p.days, p.shares, american, score, opened, close, dead, np.asarray(p.parked[plan.parked]),
                 tuple(study.ends(plan.universe, plan.rebalance, after) for after in plan.after), p.first, plan)


def runner(t: Table, leave: np.ndarray | None = None) -> Callable[[np.ndarray], list[tuple]]:
    """The engine on this table, waiting for weights: one array serves all parts, for no two of them decide on one row. `leave`: the
    evenings on which a share, if held, is given up at the next open whatever its place."""
    if leave is not None and not t.whole:
        raise ValueError("after an early sale the strategy may buy a share that a cut table does not have")
    plan, no, on = t.plan, np.zeros(t.score.shape), np.ones(len(t.days))
    leave = no.astype(bool) if leave is None else leave
    return lambda raw: [engine()(t.opened, t.close, t.score, leave, t.dead, no, raw, ends, on, t.parked, plan.hold, plan.size, keep(plan), plan.reweight, plan.refill, plan.stop, plan.trail, plan.longest,
                                 plan.cooldown, costs.BASE.buy, costs.BASE.sell, costs.BASE.park, t.first) for ends in t.ends]


def run(t: Table, raw: np.ndarray | None = None, leave: np.ndarray | None = None) -> dict:
    """What study.run does, on this table: four parts side by side, made equal each new year. `each`: the parts alone."""
    each = runner(t, leave)(np.full(t.score.shape, np.nan) if raw is None else raw)
    values, _, invested, turnover = study.combined(each, t.days[t.first:])
    return {"values": pd.Series(values, index=t.days[t.first:]), "each": each, "turnover": 100 * turnover, "invested": 100 * float(invested.mean())}


def together(each: list[tuple], days: pd.DatetimeIndex) -> np.ndarray:
    """The values of study.combined, a year at a time instead of a day: for the thousands of lots."""
    parts, out, before = np.array([one[0] for one in each]), np.empty(len(days)), 1.0
    for a, b in itertools.pairwise([0, *(np.flatnonzero(np.diff(days.year)) + 1), len(days)]):
        out[a:b] = before * (parts[:, a:b] / (parts[:, a - 1:a] if a else 1.0)).mean(axis=0)
        before = out[b - 1]
    return out


def keep(plan: spec.Plan) -> int:
    """The place within which a held share stays."""
    return max(plan.hold, round(plan.hold * plan.keep))


def account(t: Table, part: int, raw: np.ndarray | None = None) -> tuple[pd.Series, list[int], dict[int, np.ndarray]]:
    """One part of the money told a second time, in plain Python and share by share: daily values, how many shares it owns, and
    {row of a decision: columns to hold from the next open}. Slow, and the only one that says what was chosen; the engine must agree.

    In the engine's order of adding and multiplying: when Seoul is closed and its sales wait, New York's purchases get no money or a
    last digit of it, and a share owned by a last digit counts as held at the next decision."""
    plan, buy, sell = t.plan, 1 + costs.BASE.buy + costs.BASE.park, 1 - costs.BASE.sell - costs.BASE.park
    owned, goal, waited, idle, last = {}, {}, {}, 1.0, np.array(t.close[t.first - 1])  # shares; the part of the money each should be; sessions an order waits
    values, count, chosen = [], [], {}
    for day in range(t.first - 1, len(t.days)):
        if day >= t.first:
            opened = t.opened[day]
            idle *= 1 + t.parked[day]
            worth = idle
            for j in sorted(owned):
                worth += owned[j] * (opened[j] if opened[j] > 0 else last[j])
            need = 0.0
            for j in sorted(goal):
                if not opened[j] > 0:
                    waited[j] = waited.get(j, 0) + 1
                    if j not in owned and waited[j] >= WAIT:
                        del goal[j]
                    continue
                change = goal[j] * worth - owned.get(j, 0.0) * opened[j]
                if change < 0:
                    idle -= change * sell
                    owned[j] = goal.pop(j) * worth / opened[j]
                    if not owned[j]:
                        del owned[j]
                else:
                    need += change * buy
            paid = min(1.0, max(idle, 0.0) / need) if need > 0 else 0.0  # sales in a market that is closed today bring no money yet
            for j in sorted(j for j in goal if opened[j] > 0):
                amount = (goal.pop(j) * worth - owned.get(j, 0.0) * opened[j]) * paid
                idle -= amount * buy
                if more := owned.get(j, 0.0) + amount / opened[j]:
                    owned[j] = more
            last = np.where(t.close[day] > 0, t.close[day], last)
            stocks = 0.0
            for j in sorted(owned):
                stocks += owned[j] * last[j]
            values.append(idle + stocks)
            count.append(len(owned))
        leaving = {j for j, part_of in goal.items() if j in owned and part_of == 0} | {j for j in owned if t.dead[day, j]}
        if t.ends[part][day] or day == t.first - 1:
            may = np.flatnonzero(np.isfinite(t.score[day]))
            ranked = may[np.argsort(-t.score[day, may], kind="mergesort")].tolist()
            stay = [j for j in ranked[:keep(plan)] if j in owned and j not in leaving]
            mine = sorted(stay + [j for j in ranked if j not in owned and not t.dead[day, j]][:plan.hold - len(stay)])
            weigh = 0.0 if raw is None else sum(raw[day, j] for j in mine)
            goal = dict.fromkeys(owned, 0.0) | {j: len(mine) * plan.size * raw[day, j] / weigh if weigh else plan.size for j in mine}
            waited, chosen[day] = {}, np.array(mine, dtype=int)
        else:
            goal = {j: part_of for j, part_of in goal.items() if j in owned or not t.dead[day, j]} | dict.fromkeys(leaving, 0.0)
    return pd.Series(values, index=t.days[t.first:]), count, chosen


def cut(t: Table, chosen: list[dict[int, np.ndarray]]) -> tuple[Table, list[dict[int, np.ndarray]]]:
    """Only the shares ever chosen, and on a deciding row only those it chose: then weights can change what is earned and never what is held."""
    columns = np.array(sorted({int(j) for mine in chosen for own in mine.values() for j in own}))
    at = {int(j): k for k, j in enumerate(columns)}
    small = [{row: np.array([at[int(j)] for j in own], dtype=int) for row, own in mine.items()} for mine in chosen]
    for row in (row for k, mine in enumerate(small) for row in mine if row >= t.first and any(row in other for other in small[:k])):
        raise AssertionError(f"two parts of the money decide on {t.days[row]:%Y-%m-%d}")
    score = np.full((len(t.days), len(columns)), np.nan)
    for mine in small:
        for row, own in mine.items():
            score[row, own] = t.score[row, columns[own]]
    return replace(t, whole=False, shares=[t.shares[j] for j in columns], american=t.american[columns], score=score,
                   **{k: np.ascontiguousarray(getattr(t, k)[:, columns]) for k in ("opened", "close", "dead")}), small


@functools.cache
def baseline() -> tuple[Table, list[dict[int, np.ndarray]], dict]:
    """E0: its table cut to the shares it chose, what each part chose on each deciding row, and its run."""
    t = table()
    told = [account(t, k) for k in range(len(t.ends))]
    small, chosen = cut(t, [own for _, _, own in told])
    found = run(small)
    if not all(np.array_equal(count, each[1]) and np.allclose(values, each[0], rtol=1e-9, atol=0) for (values, count, _), each in zip(told, found["each"])):
        raise AssertionError("the plain account and the engine disagree about what was held")
    return small, chosen, found


def proof() -> dict:
    """Without the move this is study.run and the published backtest, digit for digit; with fewer columns nothing changes."""
    t = table(moved=False)
    own, theirs = run(t), study.run(t.plan)
    past, small = json.loads(lake.GOLD_BACKTEST.read_text(encoding="utf-8"))["values"], baseline()[2]
    return {"as study.run": bool(np.array_equal(own["values"].to_numpy(), theirs["values"])), "as backtest.json": (100 * shown(own["values"])).round(2).tolist() == past,
            "sessions": len(past), "fewer columns": bool(np.array_equal(small["values"], run(table())["values"])),
            "a year at a time": bool(np.allclose(together(small["each"], small["values"].index), small["values"], rtol=1e-12, atol=0))}


def beside() -> dict[str, pd.DataFrame]:
    """The published rule and E0 at full precision, over the stretches that are quoted and year by year. The engine counts turnover
    over the whole time only."""
    lines = {"published": run(table(moved=False)), "E0": baseline()[2]}
    stretches = [{"from": f"{start:%Y-%m-%d}", "line": line, **curve.measure(own["values"][start:]), "turnover": own["turnover"] if start == own["values"].index[0] else None}
                 for start in (lines["E0"]["values"].index[0], pd.Timestamp("2016-12-30"), pd.Timestamp("2019-12-31")) for line, own in lines.items()]
    ends = pd.DataFrame({line: own["values"].groupby(own["values"].index.year).last() for line, own in lines.items()})
    years = 100 * (ends / ends.shift(1).fillna(1.0) - 1)
    return {"evening": pd.DataFrame(stretches), "evening_years": years.assign(difference=years["E0"] - years["published"]).rename_axis("year").reset_index()}


def shown(values: pd.Series) -> pd.Series:
    """On the days of the site, whose first, 2020-01-01, stands for the last close of 2019: 1 there."""
    days = pd.to_datetime(json.loads(lake.GOLD_BACKTEST.read_text(encoding="utf-8"))["dates"])
    own = values.reindex(days, method="ffill")
    return own / own.iloc[0]


def save(name: str, values: pd.Series, turnover: float, coverage: dict) -> list:
    """The line from the start of 2020, and the whole of it from 2008 as {name}_long."""
    kinds = {name: shown(values), f"{name}_long": values / values.iloc[0]}
    return [curve.save(curve.Curve(kind, own, BASIS, VALUED, TRADED, PAID, turnover, f"{own.index[-1]:%Y-%m-%d}", coverage=coverage)) for kind, own in kinds.items()]
