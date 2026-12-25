"""What the followed strategy holds now, on the public pipeline's own prices.

    recent(day, since, others)  the shares with a report and `others`, as the panel POOL has them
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

from verdict.factory import panel
from verdict.factory.expr import Formulas
from verdict.factory.spec import Plan, SpecError
from verdict.market import members
from verdict.prices.calendars import month_ended
from verdict.prices.indices import load_kospi, load_sp500

FOLLOWED = "dual-momentum"  # the strategy file the site follows
HOME = re.compile(r"home > mean\(home, (\d+)\)")  # the filter that asks whether a share's own country is going up
RECORDED = 40  # a decision looks at the first 30


@dataclass(frozen=True)
class Quotes:
    days: pd.DatetimeIndex           # the sessions of both countries
    shares: list[str]                # KR_005930
    fields: dict[str, np.ndarray]
    member: np.ndarray
    opened: np.ndarray               # what an order is filled at, in won
    won: np.ndarray                  # the closes in won
    dead: np.ndarray                 # no longer traded
    sessions: list[tuple[np.ndarray, np.ndarray]]  # panel.sessions(days, shares): asked once, for it reads both indexes

    def until(self, day: dt.date) -> Quotes:
        """As they stood at the close of `day`."""
        n = int(self.days.searchsorted(pd.Timestamp(day), side="right"))
        return replace(self, days=self.days[:n], fields={k: v[:n] for k, v in self.fields.items()}, sessions=[(rows[rows < n], columns) for rows, columns in self.sessions],
                       **{k: getattr(self, k)[:n] for k in ("member", "opened", "won", "dead")})


@dataclass(frozen=True)
class Decision:
    shares: tuple[str, ...]          # to hold from the next open, strongest first; the places left over stay in the funds
    ranked: tuple[str, ...]          # every share that may be held, strongest first
    ahead: tuple[str, ...]           # the same if the index of every country were above its average
    gap: dict[str, float]            # % of each country's index over that average


def levels() -> pd.DataFrame:
    """The index that decides for each country's shares, on the sessions of both: a day off repeats the close before."""
    return pd.DataFrame({"KR": load_kospi(), "US": load_sp500()}).ffill()


def recent(day: pd.Timestamp, since: pd.Timestamp, others: set[str]) -> Quotes:
    """Everything known at the close of `day`, from `since` on, about the shares with a report and `others`. Without the
    private lists no share is known to be in an index."""
    home, reports = levels()[since:day], panel.buy_reports()
    names = set(reports.loc[(reports["day"] >= since) & (reports["day"] <= day), "share"]) | others
    fields, member, _, close, rate, gone, shares = panel.quoted(sorted(names), home.index)
    listed = members.inside(home.index, shares) if members.known() else np.zeros(member.shape, bool)
    fields |= {"home": home[[share[:2] for share in shares]].to_numpy(np.float64), "in_index": listed}
    return Quotes(home.index, shares, fields, member | listed & np.isfinite(fields["close"]), *panel.fills(fields, close, rate, gone), panel.sessions(home.index, shares))


def average(plan: Plan) -> int:
    """The average each country's index is compared with, in sessions."""
    found = [test for text in plan.filters if (test := HOME.fullmatch(text))]
    if len(found) != 1 or plan.market:
        raise SpecError("only a file with the filter `home > mean(home, n)` and without [market] can be followed")
    return int(found[0][1])


def decide(plan: Plan, quotes: Quotes, held: set[str] = frozenset()) -> Decision:
    if plan.rebalance != "monthly" or plan.parked != "allweather" or plan.cooldown or plan.check != "rebalance" or plan.refill or plan.when or plan.weight or plan.stop or plan.trail or plan.longest:
        raise SpecError("a plan that trades between two decisions cannot be followed from its last one")
    n, f = average(plan), Formulas(quotes.fields, quotes.member, sessions=quotes.sessions)
    score = np.broadcast_to(f(plan.score), quotes.member.shape)[-1]
    ok, up = quotes.member[-1] & np.isfinite(score), None
    for text in plan.filters:
        passed = f.test(text)[-1]
        if HOME.fullmatch(text):
            up = passed
        else:
            ok &= passed
    order = np.flatnonzero(ok)
    order = order[np.argsort(-score[order], kind="mergesort")]
    ranked = [quotes.shares[j] for j in order if up[j]]
    # A held share stays while it ranks within hold x keep; the best of the rest take the empty places.
    stay = [s for s in ranked[:max(plan.hold, round(plan.hold * plan.keep))] if s in held][:plan.hold]
    chosen = {*stay, *[s for s in ranked if s not in held][:plan.hold - len(stay)]}
    over = 100 * (quotes.fields["home"][-1] / f(f"mean(home, {n})")[-1] - 1)
    return Decision(tuple(s for s in ranked if s in chosen), tuple(ranked), tuple(quotes.shares[j] for j in order),
                    {share[:2]: float(over[j]) for j, share in enumerate(quotes.shares)})


def decisions(plan: Plan, today: dt.date, quotes: Quotes, before: dict[int, dict], lacking: Callable[[dt.date], str]) -> list[dict]:
    """The standing decision of each part of the money. One that was recorded is never worked out again: a report or a price
    corrected later must not change what was already bought. While something is `lacking` for a day, the decision before it stands."""
    out = []
    for after in plan.after:
        day, last = month_ended(today, after), before.get(after)
        if last and last["day"] == day.isoformat():
            out.append(last)
        elif why := lacking(day):
            print(f"::warning::nothing is decided on the closes of {day} yet, {why}; what was decided before stands")
            out.append(last or {"after": after, "day": "", "shares": []})
        else:
            found = decide(plan, quotes.until(day), set(last["shares"]) if last else frozenset())
            out.append({"after": after, "day": day.isoformat(), "gap": {market: round(gap, 2) for market, gap in found.gap.items()},
                        "shares": list(found.shares), "ranked": list(found.ranked[:RECORDED])})
    return out
