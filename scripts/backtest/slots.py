# -*- coding: utf-8 -*-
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

from dataclasses import dataclass

import numpy as np

from .config import CASH_YIELD_DAILY
from .costs import Costs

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


def run(p: Panel, policy: Policy, costs: Costs, first: int) -> dict:
    """Simulate from the open of day `first`, decided at the close before it. Values start at 1."""
    days, shares = p.close.shape
    cap = policy.cap or policy.slots
    strength = np.nan_to_num(np.maximum(p.strength, 0))
    claims = np.where(p.buyable, strength, 0.0)
    owned: list[list[float]] = []   # one lot per slot: [share index, quantity, price paid]
    blocked = np.zeros(shares, dtype=int)
    cash, turnover, trades = 1.0, 0.0, 0
    values, held, largest, invested = [], [], [], []
    sell: list[int] = []
    buy: list[int] = []

    def decide(t: int) -> None:
        nonlocal sell, buy
        sell, buy = [], []
        count = np.zeros(shares, dtype=int)
        keep = []
        for at, (i, _, paid) in enumerate(owned):
            i = int(i)
            loss = p.close[t, i] < paid * (1 - policy.stop)
            if loss:
                blocked[i] = t + COOLDOWN
            if loss or not p.intact[t, i]:
                sell.append(at)
            else:
                keep.append(at)
                count[i] += 1
        claim = np.where(blocked >= t, 0.0, claims[t]) if blocked.any() else claims[t]
        wanted = np.flatnonzero(claim)
        if not len(wanted):
            return

        def best() -> tuple[int, float]:
            worth = np.where(count[wanted] < cap, claim[wanted] / (count[wanted] + 1.0) ** policy.spread, 0.0)
            at = int(worth.argmax())
            return int(wanted[at]), float(worth[at])

        for _ in range(policy.slots - len(keep)):
            i, worth = best()
            if worth <= 0:
                return
            buy.append(i)
            count[i] += 1
        if policy.margin is None:
            return
        for _ in range(policy.slots):
            i, worth = best()
            rivals = [at for at in keep if int(owned[at][0]) != i]
            if worth <= 0 or not rivals:
                return
            weakest = min(rivals, key=lambda at: strength[t, int(owned[at][0])] / count[int(owned[at][0])] ** policy.spread)
            j = int(owned[weakest][0])
            if worth <= (1 + policy.margin) * strength[t, j] / count[j] ** policy.spread:
                return
            keep.remove(weakest)
            sell.append(weakest)
            buy.append(i)
            count[j] -= 1
            count[i] += 1

    decide(first - 1)
    for t in range(first, days):
        cash *= 1 + CASH_YIELD_DAILY
        price = p.open[t]
        worth = cash + sum(q * p.close[t - 1, int(i)] for i, q, _ in owned)
        gone = {at for at in sell if price[int(owned[at][0])] > 0}
        for at in gone:
            i, q, _ = owned[at]
            cash += q * price[int(i)] * (1 - costs.sell)
            turnover += q * price[int(i)] / worth
            trades += 1
        owned = [lot for at, lot in enumerate(owned) if at not in gone]
        for i in buy:
            free = policy.slots - len(owned)
            if free <= 0:
                break
            if price[i] > 0:
                budget = cash / free
                owned.append([i, budget * (1 - costs.buy) / price[i], price[i]])
                cash -= budget
        weights = np.zeros(shares)
        for i, q, _ in owned:
            weights[int(i)] += q * p.close[t, int(i)]
        total = cash + weights.sum()
        values.append(total)
        held.append(int((weights > 0).sum()))
        largest.append(weights.max() / total)
        invested.append(weights.sum() / total)
        decide(t)
    years = len(values) / 252
    return {"values": np.array(values), "turnover": turnover / years, "trades": trades,
            "names": float(np.mean(held)), "largest": 100 * float(np.mean(largest)),
            "largest_ever": 100 * float(np.max(largest)), "invested": 100 * float(np.mean(invested))}
