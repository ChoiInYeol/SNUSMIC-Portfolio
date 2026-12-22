"""What a strategy file holds now, on the public pipeline's own prices: the nightly run needs no private data.

    recent(day)                 the report shares as REPORTS has them, over the few years a formula looks back on
    decide(plan, quotes, held)  the same choice engine.py makes at a rebalance, for one day

Only files that decide at a period's end and never sell between two decisions can be followed this way: the shares held
are then the last decision's, and need no simulation. Anything else is refused.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np
import pandas as pd

from . import panel
from .expr import Formulas
from .spec import Plan, SpecError

YEARS = panel.REPORT_YEARS + 1


@dataclass(frozen=True)
class Quotes:
    days: pd.DatetimeIndex
    shares: list[str]                # KR_005930
    fields: dict[str, np.ndarray]
    member: np.ndarray


@dataclass(frozen=True)
class Decision:
    up: bool                         # shares are held at all
    gap: float                       # % of the index over its average
    shares: tuple[str, ...]          # to hold from the next open, strongest first; none while not up
    ranked: tuple[str, ...]          # every share that passes, strongest first


def recent(day: pd.Timestamp) -> Quotes:
    """Everything known at the close of `day`."""
    from backtest.warehouse import load_kospi, load_sp500
    since = day - pd.DateOffset(years=YEARS)
    kospi = load_kospi()
    days = kospi.index.union(load_sp500().index)
    days = days[(days > since) & (days <= day)]
    reports = panel._reports()
    names = sorted(set(reports.loc[(reports["day"] > since) & (reports["day"] <= day), "share"]))
    fields, member, *_, shares = panel._quoted(names, days)
    return Quotes(days, shares, {**fields, "index": kospi.reindex(kospi.index.union(days)).ffill().reindex(days).to_numpy(np.float64)[:, None]}, member)


def average(plan: Plan) -> int:
    """The index average the plan's market condition compares with."""
    found = re.fullmatch(r"index > mean\(index, (\d+)\)", plan.market or "")
    if not found:
        raise SpecError(f"only `index > mean(index, n)` can be followed, not {plan.market!r}")
    return int(found[1])


def decide(plan: Plan, quotes: Quotes, held: set[str] = frozenset()) -> Decision:
    if plan.rebalance == "daily" or plan.check != "rebalance" or plan.refill or plan.when or plan.weight or plan.stop or plan.trail or plan.longest:
        raise SpecError("a plan that trades between two decisions cannot be followed from its last one")
    f = Formulas(quotes.fields, quotes.member)
    ok = quotes.member[-1].copy()
    for test in plan.filters:
        ok &= f.test(test)[-1]
    score = np.where(ok, f(plan.score)[-1], np.nan)
    order = np.flatnonzero(np.isfinite(score))
    ranked = [quotes.shares[j] for j in order[np.argsort(-score[order], kind="mergesort")]]
    level = quotes.fields["index"][:, 0]
    gap = 100 * (level[-1] / level[-average(plan):].mean() - 1)
    # A held share stays while it ranks within hold x keep; the best of the rest take the empty places.
    stay = [s for s in ranked[:max(plan.hold, round(plan.hold * plan.keep))] if s in held][:plan.hold]
    chosen = {*stay, *[s for s in ranked if s not in held][:plan.hold - len(stay)]}
    return Decision(bool(gap > 0), float(gap), tuple(s for s in ranked if s in chosen) if gap > 0 else (), tuple(ranked))
