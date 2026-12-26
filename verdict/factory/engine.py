"""One simulation for every strategy file: decided at a close, traded at the next open, costs both ways.

Money not in shares earns `parked` (cash or a portfolio of funds). A share without an open that day waits: a sale
until it trades, a purchase for WAIT sessions (the two markets of a report list close on different holidays). A delisted
one is sold at its last close. Between rebalances shares leave by their exits, and with `refill` the best share not yet
held takes the empty place at once.
"""
from __future__ import annotations

import functools

import numpy as np

WAIT = 5
VERSION = 4  # raised when the same setting would give another result, so that older trials are not taken as known


@functools.cache
def engine():
    import numba
    return numba.njit(cache=True, nogil=True)(_simulate)


def _simulate(opened, close, score, leave, dead, atr, raw, rebalance, on, parked, hold, size, keep_rank, reweight, refill, stop, trail, longest, cooldown,
              buy_cost, sell_cost, park_cost, first):
    """Daily values from day `first` (1 at the close before it), shares held, part invested, and yearly turnover.

    score: NaN is not eligible. raw: relative weights, NaN where equal weights are used. on: part of the money that may be in
    shares. size: the part of the money one share gets, 1 / hold as a rule. keep_rank: a held share stays while its place is
    within it. reweight: a rebalance sets every share to its size again never (0), always (1) or when it buys or sells one (2).
    stop, trail, longest: 0 is none. The trailing stop only ever rises.
    """
    days, shares = close.shape
    quantity, paid, peak, floor = np.zeros(shares), np.zeros(shares), np.zeros(shares), np.zeros(shares)
    since, barred = np.zeros(shares, np.int64), np.full(shares, -1)
    goal = np.full(shares, np.nan)  # NaN: leave as it is. Otherwise the part of the money it should be.
    asked = np.zeros(shares, np.int64)  # sessions a purchase has waited
    idle, turnover, total = 1.0, 0.0, 1.0
    values, count, invested = np.zeros(days - first), np.zeros(days - first), np.zeros(days - first)
    last = close[max(first - 1, 0)].copy()
    place = np.zeros(shares, np.int64)
    for t in range(first - 1, days):
        if t >= first:
            idle *= 1 + parked[t]
            worth = idle
            for i in range(shares):
                if quantity[i] > 0:
                    price = opened[t, i] if opened[t, i] > 0 else last[i]
                    worth += quantity[i] * price
            # Sales first, then purchases with what there is.
            need = 0.0
            for i in range(shares):
                if goal[i] == goal[i]:
                    price = opened[t, i]
                    if not price > 0:
                        if quantity[i] == 0:
                            asked[i] += 1
                            if asked[i] >= WAIT:
                                goal[i] = np.nan  # the next decision may ask again
                        continue
                    change = goal[i] * worth - quantity[i] * price
                    if change < 0:
                        amount = -change
                        idle += amount * (1 - sell_cost - park_cost)
                        turnover += amount / worth
                        quantity[i] = goal[i] * worth / price if goal[i] > 0 else 0.0
                        goal[i] = np.nan
                    elif change > 0:
                        need += change * (1 + buy_cost + park_cost)
                    else:
                        goal[i] = np.nan
            part = min(1.0, max(idle, 0.0) / need) if need > 0 else 0.0  # a remainder below zero would leave holdings below zero
            for i in range(shares):
                if goal[i] == goal[i] and opened[t, i] > 0:
                    price = opened[t, i]
                    amount = (goal[i] * worth - quantity[i] * price) * part
                    if quantity[i] == 0:
                        paid[i], peak[i], since[i], floor[i] = price, price, t, 0.0
                    quantity[i] += amount / price
                    idle -= amount * (1 + buy_cost + park_cost)
                    turnover += amount / worth
                    goal[i] = np.nan
            stocks, held = 0.0, 0
            for i in range(shares):
                if close[t, i] > 0:
                    last[i] = close[t, i]
                if quantity[i] > 0:
                    stocks += quantity[i] * last[i]
                    held += 1
                    peak[i] = max(peak[i], last[i])
            total = idle + stocks
            values[t - first], count[t - first], invested[t - first] = total, held, stocks / total

        # ── Decide at this close ──
        held = 0
        for i in range(shares):
            if quantity[i] > 0:
                if goal[i] == goal[i] and goal[i] == 0:
                    continue  # still waiting to be sold
                out = dead[t, i] or leave[t, i]
                out = out or (stop > 0 and last[i] < paid[i] * (1 - stop))
                if trail > 0 and atr[t, i] > 0:
                    floor[i] = max(floor[i], peak[i] - trail * atr[t, i])
                out = out or last[i] < floor[i]
                out = out or (longest > 0 and t - since[i] >= longest)
                if out:
                    goal[i], barred[i] = 0.0, t + cooldown
                elif on[t] <= 0:
                    goal[i] = 0.0
                else:
                    held += 1
            elif on[t] <= 0 or dead[t, i] or leave[t, i]:
                goal[i] = np.nan  # no longer wanted before it could be bought
        if on[t] <= 0:
            continue
        fresh = rebalance[t] or (t > 0 and on[t - 1] <= 0) or t == first - 1
        if not fresh and not (refill and held < hold):
            continue
        ok = np.flatnonzero(np.isfinite(score[t]))
        order = ok[np.argsort(-score[t, ok], kind="mergesort")]
        for i in range(shares):
            if quantity[i] == 0:
                goal[i] = np.nan  # decided afresh, a waiting purchase too
        place[:] = shares
        for k in range(len(order)):
            place[order[k]] = k
        chosen = np.zeros(shares, np.bool_)
        filled, changed = 0, False
        for i in range(shares):  # what is held and still good enough
            if quantity[i] > 0 and not (goal[i] == 0.0):
                if not fresh or place[i] < keep_rank:
                    chosen[i] = True
                    filled += 1
                else:
                    goal[i], changed = 0.0, True
        while filled > hold:  # more kept than places (the list was shortened): the lowest go
            worst = -1
            for i in range(shares):
                if chosen[i] and (worst < 0 or place[i] > place[worst]):
                    worst = i
            chosen[worst] = False
            goal[worst], changed = 0.0, True
            filled -= 1
        for i in order:
            if filled >= hold:
                break
            if not chosen[i] and quantity[i] == 0 and barred[i] < t and not dead[t, i]:
                chosen[i] = True
                filled += 1
                goal[i], asked[i], changed = on[t] * size, 0, True
        if fresh and (reweight == 1 or (reweight == 2 and changed) or on[t] != on[t - 1]):
            weigh = 0.0
            for i in range(shares):
                if chosen[i] and raw[t, i] > 0:
                    weigh += raw[t, i]
            for i in range(shares):
                if chosen[i]:
                    goal[i] = on[t] * size if not weigh > 0 else (on[t] * filled * size * raw[t, i] / weigh if raw[t, i] > 0 else 0.0)
    return values, count, invested, turnover / 2 / (len(values) / 252)
