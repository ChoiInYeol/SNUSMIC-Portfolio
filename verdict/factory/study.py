"""Run a strategy file as it stands: its formulas, the closes that decide, and what the money became day by day.

factory/sweep.py does the same for every setting of a file at once; what the numbers are worth is said by factory/windows.py.
"""
from __future__ import annotations

import functools

import numpy as np
import pandas as pd

from verdict.backtest import costs
from verdict.backtest.config import CASH_YIELD_DAILY
from verdict.factory import panel as panels
from verdict.factory.engine import engine
from verdict.factory.expr import FormulaError, Formulas
from verdict.factory.spec import Plan
from verdict.prices.indices import load_kospi

CACHE_BYTES = 8e9


@functools.cache
def formulas(universe: str) -> Formulas:
    p = panels.load(universe)
    fields = {k: np.asarray(v) for k, v in p.fields.items()}
    return Formulas(fields, np.asarray(p.member), int(CACHE_BYTES / (p.member.size * 8)), panels.sessions(p.days, p.shares))


@functools.cache
def ends(universe: str, every: str, after: int = 0) -> np.ndarray:
    """The closes that decide: a period's last Korean session, as on the live list, or `after` sessions later."""
    days = panels.load(universe).days
    if every == "daily":
        return np.ones(len(days), bool)
    at = np.arange(len(days))
    if universe.startswith(("REPORTS", "POOL")):  # their days are both countries', and the American ones go on after Seoul's year ends
        at = np.flatnonzero(days.isin(load_kospi().index))
    period = days[at].to_period({"weekly": "W", "monthly": "M", "quarterly": "Q"}[every])
    ends = np.flatnonzero(period[1:] != period[:-1]) + after  # the running period is not over
    out = np.zeros(len(days), bool)
    out[at[ends[ends < len(at)]]] = True
    return out


def market_on(plan: Plan, days: int, after: int = 0) -> np.ndarray:
    if plan.market is None:
        return np.ones(days)
    on = formulas(plan.universe)(plan.market)
    if on.shape[1] != 1:
        raise FormulaError(f"[market] must be about the index, not each share: {plan.market}")
    on = np.clip(np.nan_to_num(on[:, 0].astype(np.float64)), 0, 1)
    if plan.check == "rebalance":
        at = np.flatnonzero(ends(plan.universe, plan.rebalance, after))
        last = np.searchsorted(at, np.arange(days), side="right") - 1
        on = np.where(last >= 0, on[at[np.maximum(last, 0)]], 0.0)
    return on


def scored(plan: Plan) -> np.ndarray:
    """What the plan ranks by, NaN where a share may not be held."""
    p, f = panels.load(plan.universe), formulas(plan.universe)
    ok = np.asarray(p.member)
    for test in plan.filters:
        ok = ok & f.test(test)
    return np.where(ok, np.broadcast_to(f(plan.score), ok.shape), np.nan)


def run(plan: Plan) -> dict:
    """Daily values from the first day on, with how the money was held."""
    p, f, score = panels.load(plan.universe), formulas(plan.universe), scored(plan)
    shape = score.shape
    leave = np.broadcast_to(f.test(plan.when), shape) if plan.when else np.zeros(shape, bool)
    atr = in_won(p, f(plan.distance)) if plan.trail else np.zeros(shape)
    raw = np.broadcast_to(f(plan.weight), shape) if plan.weight else np.full(shape, np.nan)
    values, count, invested, turnover = combined([engine()(
        np.asarray(p.trade_open), np.asarray(p.trade_close), score, np.ascontiguousarray(leave), np.asarray(p.dead), np.ascontiguousarray(atr),
        np.ascontiguousarray(raw).astype(np.float64), ends(plan.universe, plan.rebalance, after), market_on(plan, shape[0], after), np.asarray(p.parked[plan.parked]),
        plan.hold, plan.size, plan.stays, plan.reweight, plan.refill, plan.stop, plan.trail, plan.longest, plan.cooldown,
        costs.BASE.buy, costs.BASE.sell, 0.0 if plan.parked == "cash" else costs.BASE.park, p.first) for after in plan.after], p.days[p.first:])
    held = count[count > 0]
    return {"values": values, "count": float(held.mean()) if len(held) else 0.0, "invested": 100 * float(invested.mean()), "turnover": 100 * turnover, "exposure": invested}


def combined(runs: list[tuple], days: pd.DatetimeIndex) -> tuple:
    """Equal parts of the money that run side by side and are made equal again each new year."""
    if len(runs) == 1:
        return runs[0]
    values, counts, invested = (np.array([r[k] for r in runs]) for k in range(3))
    moves = values / np.concatenate([np.ones((len(runs), 1)), values[:, :-1]], axis=1)
    part, total, exposure = np.full(len(runs), 1 / len(runs)), np.empty(len(days)), np.empty(len(days))
    for t in range(len(days)):
        if t and days[t].year != days[t - 1].year:
            part[:] = part.sum() / len(part)
        part *= moves[:, t]
        total[t] = part.sum()
        exposure[t] = part @ invested[:, t] / total[t]
    return total, counts.max(axis=0), exposure, float(np.mean([r[3] for r in runs]))


def in_won(p: panels.Panel, own: np.ndarray) -> np.ndarray:
    """A distance in the share's own currency, in the currency it is traded in here."""
    return own * np.asarray(p.trade_close) / np.asarray(p.fields["close"])


def measure(v: np.ndarray, b: np.ndarray, days: pd.DatetimeIndex) -> dict:
    """Daily values beside an index, both 1 before the first day: yearly return, fall, Sharpe, and the yearly log gap with its t."""
    years = max((days[-1] - days[0]).days / 365.25, 1e-9)
    moves = np.diff(np.log(np.concatenate([[1.0], v]))), np.diff(np.log(np.concatenate([[1.0], b])))
    month = days.year * 12 + days.month
    gap = np.bincount(month - month[0], weights=moves[0] - moves[1])
    excess = np.expm1(moves[0]) - CASH_YIELD_DAILY
    spread = gap.std(ddof=1) if len(gap) > 2 else np.nan
    return {"cagr": 100 * (v[-1] ** (1 / years) - 1), "index_cagr": 100 * (b[-1] ** (1 / years) - 1),
            "mdd": 100 * float((v / np.maximum.accumulate(np.concatenate([[1.0], v]))[1:] - 1).min()),
            "index_mdd": 100 * float((b / np.maximum.accumulate(np.concatenate([[1.0], b]))[1:] - 1).min()),
            "sharpe": float(excess.mean() / max(excess.std(), 1e-12) * np.sqrt(252)),
            "gap": 1200 * float(gap.mean()), "error": 1200 * 1.97 * float(spread) / np.sqrt(len(gap)),
            "t": float(gap.mean() / spread * np.sqrt(len(gap))) if spread > 1e-12 else 0.0}
