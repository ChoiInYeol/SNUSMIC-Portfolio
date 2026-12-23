"""Limited capital in a fixed number of slots, each held by whichever share deserves it most today.

A holding keeps its slot only while nothing better wants it. At every close the engine
1. frees the slots of shares that broke their trend or fell `stop` below the price paid,
2. gives every free slot to the candidate with the highest claim,
3. with `margin`, takes a slot from the weakest holding when a candidate's claim is more than (1 + margin)
   times the holding's, and repeats until nothing qualifies. `margin=None` never swaps.

The claim of a share's k-th slot is its strength / k ** spread. `spread=1` divides slots in proportion to
strength (the D'Hondt rule), 0.5 in proportion to its square, and 0 lets the strongest share take every slot;
`cap=1` forbids a second slot. Trades happen at the next open; a share without an open that day waits. Free cash
is divided over the free slots, so the portfolio is fully invested when every slot is taken. Long only.
"""
from __future__ import annotations

import functools
from dataclasses import dataclass

import numpy as np

from verdict.backtest import costs
from verdict.backtest.config import CASH_YIELD_DAILY

STOP = 0.08       # Minervini: cut a loss at 7-8%
COOLDOWN = 21     # sessions before a stopped share may be bought again


@dataclass(frozen=True)
class Panel:
    """Days by shares. Everything in row t is known at the close of day t, except `open`."""
    open: np.ndarray      # NaN: not trading that day
    close: np.ndarray     # last known price
    strength: np.ndarray  # ranks shares against each other; NaN or <= 0 has no claim
    buyable: np.ndarray   # passes every entry condition
    intact: np.ndarray    # the trend still holds


@dataclass(frozen=True)
class Policy:
    slots: int = 10
    margin: float | None = 0.25
    spread: float = 1.0
    cap: int | None = None
    stop: float = STOP


def run(p: Panel, policy: Policy, costs: costs.Costs, first: int) -> dict:
    """Simulate from the open of day `first`, decided at the close before it. Values start at 1."""
    margin = np.inf if policy.margin is None else policy.margin
    values, held, largest, invested, turnover, trades = _engine()(
        np.asarray(p.open, dtype=np.float64), np.asarray(p.close, dtype=np.float64), np.asarray(p.strength, dtype=np.float64),
        np.asarray(p.buyable, dtype=np.bool_), np.asarray(p.intact, dtype=np.bool_), policy.slots, float(margin), float(policy.spread),
        policy.cap or policy.slots, float(policy.stop), costs.buy, costs.sell, first, COOLDOWN, CASH_YIELD_DAILY)
    years = len(values) / 252
    return {"values": values, "turnover": turnover / years, "trades": int(trades),
            "names": float(np.mean(held)), "largest": 100 * float(np.mean(largest)),
            "largest_ever": 100 * float(np.max(largest)), "invested": 100 * float(np.mean(invested))}


@functools.cache
def _engine():
    """The loop below as machine code, compiled once and kept on disk. numba is imported only when a run needs it."""
    import numba
    global _best
    _best = numba.njit(cache=True)(_best)
    return numba.njit(cache=True)(_simulate)


def _simulate(opened, close, strength, buyable, intact, slots, margin, spread, cap, stop, buy_cost, sell_cost, first, cooldown, cash_yield):
    days, shares = close.shape
    # One lot per slot, oldest first: [share, quantity, price paid].
    lot, quantity, paid, owned = np.zeros(slots, np.int64), np.zeros(slots), np.zeros(slots), 0
    blocked = np.full(shares, -1)  # barred through that session
    wanted = np.zeros(shares, np.int64)
    selling, buying, buys = np.zeros(slots, np.bool_), np.zeros(2 * slots + 1, np.int64), 0
    cash, turnover, trades = 1.0, 0.0, 0
    values, held, largest, invested = np.zeros(days - first), np.zeros(days - first), np.zeros(days - first), np.zeros(days - first)
    weights, count = np.zeros(shares), np.zeros(shares, np.int64)
    for t in range(first - 1, days):
        if t >= first:
            cash *= 1 + cash_yield
            worth = cash
            for at in range(owned):
                worth += quantity[at] * close[t - 1, lot[at]]
            left = 0
            for at in range(owned):
                price = opened[t, lot[at]]
                if selling[at] and price > 0:
                    cash += quantity[at] * price * (1 - sell_cost)
                    turnover += quantity[at] * price / worth
                    trades += 1
                else:
                    lot[left], quantity[left], paid[left] = lot[at], quantity[at], paid[at]
                    left += 1
            owned = left
            for b in range(buys):
                free = slots - owned
                if free <= 0:
                    break
                price = opened[t, buying[b]]
                if price > 0:
                    budget = cash / free
                    lot[owned], quantity[owned], paid[owned] = buying[b], budget * (1 - buy_cost) / price, price
                    owned += 1
                    cash -= budget
            weights[:] = 0.0
            for at in range(owned):
                weights[lot[at]] += quantity[at] * close[t, lot[at]]
            stocks, most, names = 0.0, 0.0, 0
            for at in range(owned):
                w = weights[lot[at]]
                if w > 0:  # each share once, however many lots it holds
                    stocks, most, names = stocks + w, max(most, w), names + 1
                    weights[lot[at]] = 0.0
            total = cash + stocks
            values[t - first], held[t - first], largest[t - first], invested[t - first] = total, names, most / total, stocks / total

        # Decide at this close what the next open trades.
        selling[:] = False
        buys, keeping = 0, 0
        count[:] = 0
        for at in range(owned):
            i = lot[at]
            loss = close[t, i] < paid[at] * (1 - stop)
            if loss:
                blocked[i] = t + cooldown
            if loss or not intact[t, i]:
                selling[at] = True
            else:
                keeping += 1
                count[i] += 1
        candidates = 0
        for i in range(shares):
            if buyable[t, i] and strength[t, i] > 0 and blocked[i] < t:
                wanted[candidates] = i
                candidates += 1
        for _ in range(slots - keeping):
            i, claim = _best(strength[t], wanted[:candidates], count, cap, spread)
            if claim <= 0:
                break
            buying[buys] = i
            buys += 1
            count[i] += 1
        else:
            if margin == np.inf:
                continue
            for _ in range(slots):
                i, claim = _best(strength[t], wanted[:candidates], count, cap, spread)
                weakest, weak = -1, 0.0
                for at in range(owned):
                    if not selling[at] and lot[at] != i:
                        power = strength[t, lot[at]]
                        own = (power if power > 0 else 0.0) / count[lot[at]] ** spread  # NaN counts as none
                        if weakest < 0 or own < weak:
                            weakest, weak = at, own
                if claim <= 0 or weakest < 0 or claim <= (1 + margin) * weak:
                    break
                selling[weakest] = True
                buying[buys] = i
                buys += 1
                count[lot[weakest]] -= 1
                count[i] += 1
    return values, held, largest, invested, turnover, trades


def _best(strength, wanted, count, cap, spread):
    """The candidate with the highest claim to one more slot, and that claim."""
    best, claim = -1, 0.0
    for i in wanted:
        if count[i] < cap:
            worth = strength[i] / (count[i] + 1.0) ** spread
            if worth > claim:
                best, claim = i, worth
    return best, claim
