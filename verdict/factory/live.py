"""What a followed strategy (followed.py) holds now, on the public pipeline's own prices.

    recent(day, since, others)  the shares with a report and `others`, as the panel POOL has them
    decide(plan, quotes, held)  the same choice factory/engine.py makes at a rebalance, for one day
    period_ended, period_end    the closes that decide: the last one up to a day, and the first one after it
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
from verdict.prices import indices
from verdict.prices.calendars import month_end, month_ended, week_end, week_ended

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

    def only(self, markets: tuple[str, ...]) -> Quotes:
        """The shares of these countries, up to the last close of one of their indexes."""
        own = np.array([share[:2] in markets for share in self.shares])
        if own.all():
            return self
        shares, end = [share for share, ours in zip(self.shares, own) if ours], max(load().index[-1] for market, load in (("KR", indices.load_kospi), ("US", indices.load_sp500)) if market in markets)
        return replace(self, shares=shares, fields={k: v[:, own] for k, v in self.fields.items()}, sessions=panel.sessions(self.days, shares),
                       **{k: getattr(self, k)[:, own] for k in ("member", "opened", "won", "dead")}).until(end)


@dataclass(frozen=True)
class Decision:
    shares: tuple[str, ...]          # to hold from the next open, strongest first; the places left over stay in the funds
    ranked: tuple[str, ...]          # every share that may be held, strongest first
    ahead: tuple[str, ...]           # the same if the index of every country were above its average
    gap: dict[str, float]            # % of each country's index over that average; empty for a plan that does not ask
    score: dict[str, float]          # of those in `ahead`


def levels() -> pd.DataFrame:
    """The index that decides for each country's shares, on the sessions of both: a day off repeats the close before."""
    return pd.DataFrame({"KR": indices.load_kospi(), "US": indices.load_sp500()}).ffill()


def recent(day: pd.Timestamp, since: pd.Timestamp, others: set[str]) -> Quotes:
    """Everything known at the close of `day`, from `since` on, about the shares with a report and `others`. Without the
    private lists no share is known to be in an index."""
    home, reports = levels()[since:day], panel.buy_reports()
    names = set(reports.loc[(reports["day"] >= since) & (reports["day"] <= day), "share"]) | others
    fields, member, _, close, rate, gone, shares = panel.quoted(sorted(names), home.index)
    listed = members.inside(home.index, shares) if members.known() else np.zeros(member.shape, bool)
    fields |= {"home": home[[share[:2] for share in shares]].to_numpy(np.float64), "in_index": listed}
    return Quotes(home.index, shares, fields, member | listed & np.isfinite(fields["close"]), *panel.fills(fields, close, rate, gone), panel.sessions(home.index, shares))


def average(plan: Plan) -> int | None:
    """The average each country's index is compared with, in sessions; None for a plan that holds shares at all times."""
    found = [test for text in plan.filters if (test := HOME.fullmatch(text))]
    return int(found[0][1]) if found else None


def chosen(plan: Plan, ranked: list[str], held: set[str]) -> list[str]:
    """What to hold of these shares, strongest first: one that is held stays while it ranks within plan.stays, and the best of the
    rest take the places left over."""
    stay = [s for s in ranked[:plan.stays] if s in held][:plan.hold]
    own = {*stay, *[s for s in ranked if s not in held][:plan.hold - len(stay)]}
    return [s for s in ranked if s in own]


def decide(plan: Plan, quotes: Quotes, held: set[str] = frozenset()) -> Decision:
    if plan.rebalance not in ("monthly", "weekly") or plan.parked not in ("allweather", "cash") or plan.market or plan.refill or plan.when or plan.weight or plan.stop or plan.trail or plan.longest or plan.cooldown:
        raise SpecError("a plan with one index for all shares, or one that trades between two decisions, cannot be followed from its last one")
    n, f = average(plan), Formulas(quotes.fields, quotes.member, sessions=quotes.sessions)
    score = np.broadcast_to(f(plan.score), quotes.member.shape)[-1]
    ok, up = quotes.member[-1] & np.isfinite(score), np.ones(len(quotes.shares), bool)
    for text in plan.filters:
        passed = f.test(text)[-1]
        if HOME.fullmatch(text):
            up = passed
        else:
            ok &= passed
    order = np.flatnonzero(ok)
    order = order[np.argsort(-score[order], kind="mergesort")]
    ranked = [quotes.shares[j] for j in order if up[j]]
    over = 100 * (quotes.fields["home"][-1] / f(f"mean(home, {n})")[-1] - 1) if n else ()
    return Decision(tuple(chosen(plan, ranked, held)), tuple(ranked), tuple(quotes.shares[j] for j in order),
                    {share[:2]: float(gap) for share, gap in zip(quotes.shares, over)}, {quotes.shares[j]: float(score[j]) for j in order})


def period_ended(plan: Plan, today: dt.date, after: int = 0) -> dt.date:
    """The last close that decided a part of the money, `today` included. A list of American shares goes by New York's weeks."""
    return week_ended(today, "US" if plan.universe == "US" else "KR") if plan.rebalance == "weekly" else month_ended(today, after)


def period_end(plan: Plan, today: dt.date, after: int = 0) -> dt.date:
    """The next one."""
    return week_end(today, "US" if plan.universe == "US" else "KR") if plan.rebalance == "weekly" else month_end(today, after)


def decisions(plan: Plan, today: dt.date, quotes: Quotes, before: dict[int, dict], lacking: Callable[[dt.date], str]) -> list[dict]:
    """The standing decision of each part of the money. One that was recorded is never worked out again: a report or a price
    corrected later must not change what was already bought. While something is `lacking` for a day, the decision before it stands."""
    out = []
    for after in plan.after:
        day, last = period_ended(plan, today, after), before.get(after)
        if last and last["day"] == day.isoformat():
            out.append(last)
        elif why := lacking(day):
            print(f"::warning::nothing is decided on the closes of {day} yet, {why}; what was decided before stands")
            out.append(last or {"after": after, "day": "", "shares": []})
        else:
            found = decide(plan, quotes.until(day), set(last["shares"]) if last else frozenset())
            out.append({"after": after, "day": day.isoformat(), **({"gap": {market: round(gap, 2) for market, gap in found.gap.items()}} if found.gap else {}),
                        "shares": list(found.shares), "ranked": list(found.ranked[:RECORDED])})
    return out
