"""What a strategy file holds now, on the public pipeline's own prices: the nightly run needs no private data.

    recent(day)                 the report shares as REPORTS has them, but for the market's ranks
    decide(plan, quotes, held)  the same choice factory/engine.py makes at a rebalance, for one day
    decisions(plan, ...)        where each part of the money stands, going on from what was decided before

Only files that decide at a period's end and never sell between two decisions can be followed this way: the shares held
are then the last decision's, and need no simulation. Anything else is refused.
"""
from __future__ import annotations

import datetime as dt
import re
from collections.abc import Callable
from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

from verdict.backtest.config import SIM_START
from verdict.factory import panel
from verdict.factory.expr import Formulas
from verdict.factory.spec import Plan, SpecError
from verdict.prices.calendars import month_ended
from verdict.prices.indices import load_kospi, load_sp500


@dataclass(frozen=True)
class Quotes:
    days: pd.DatetimeIndex           # the sessions of both countries
    shares: list[str]                # KR_005930
    fields: dict[str, np.ndarray]
    member: np.ndarray
    opened: np.ndarray               # what an order is filled at, in won
    won: np.ndarray                  # the closes in won
    dead: np.ndarray                 # no longer traded

    def until(self, day: dt.date) -> Quotes:
        """As they stood at the close of `day`."""
        n = int(self.days.searchsorted(pd.Timestamp(day), side="right"))
        return replace(self, days=self.days[:n], fields={k: v[:n] for k, v in self.fields.items()}, **{k: getattr(self, k)[:n] for k in ("member", "opened", "won", "dead")})


@dataclass(frozen=True)
class Decision:
    up: bool                         # shares are held at all
    gap: float                       # % of the index over its average
    shares: tuple[str, ...]          # to hold from the next open, strongest first; none while not up
    ranked: tuple[str, ...]          # every share that passes, strongest first


def recent(day: pd.Timestamp) -> Quotes:
    """Everything known at the close of `day` about the shares with a report, from two years before the backtests begin."""
    kospi = load_kospi()
    days = kospi.index.union(load_sp500().index)
    days = days[(days >= pd.Timestamp(SIM_START) - pd.DateOffset(years=2)) & (days <= day)]
    reports = panel.buy_reports()
    fields, member, _, close, rate, since, shares = panel.quoted(sorted(set(reports.loc[reports["day"] <= day, "share"])), days)
    index = kospi.reindex(kospi.index.union(days)).ffill().reindex(days).to_numpy(np.float64)[:, None]
    return Quotes(days, shares, {**fields, "index": index}, member, *panel.fills(fields, close, rate, since))


def average(plan: Plan) -> int:
    """The index average the plan's market condition compares with."""
    found = re.fullmatch(r"index > mean\(index, (\d+)\)", plan.market or "")
    if not found:
        raise SpecError(f"only `index > mean(index, n)` can be followed, not {plan.market!r}")
    return int(found[1])


def decide(plan: Plan, quotes: Quotes, held: set[str] = frozenset()) -> Decision:
    if plan.rebalance != "monthly" or plan.parked != "allweather" or plan.cooldown or plan.check != "rebalance" or plan.refill or plan.when or plan.weight or plan.stop or plan.trail or plan.longest:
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


def decisions(plan: Plan, today: dt.date, quotes: Quotes, before: dict[int, dict], ready: Callable[[dt.date], bool]) -> list[dict]:
    """The standing decision of each part of the money. One that was recorded is never worked out again: a report or a price
    corrected later must not change what was already bought. Until a day's closes are in, the decision before it stands."""
    out = []
    for after in plan.after:
        day, last = month_ended(today, after), before.get(after)
        if last and last["day"] == day.isoformat():
            out.append(last)
        elif last and not ready(day):
            print(f"::warning::the closes of {day} are not in yet; the decision of {last['day']} stands")
            out.append(last)
        else:
            found = decide(plan, quotes.until(day), set(last["shares"]) if last else frozenset())
            out.append({"after": after, "day": day.isoformat(), "up": found.up, "shares": list(found.shares), "ranked": list(found.ranked)})
    return out
