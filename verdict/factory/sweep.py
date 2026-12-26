"""Every setting of one file, however many: the rules of factory/engine.py inside one compiled loop over settings.

A million settings share a few hundred formulas, so each formula is computed once and a setting is a row of numbers
saying which ones it uses. A score's order is sorted once for every setting that uses it, and a day costs only the shares
held or waiting. factory/engine.py stays the reference: tests/test_factory.py holds the two to the same bits. What comes back
per setting is its value at the end of each month: all that factory/windows.py asks for, and small enough to keep (cache/factory/sweeps).
"""
from __future__ import annotations

import functools
import json
import os

import numpy as np
import pandas as pd

from verdict.backtest import costs
from verdict.factory import panel as panels, study
from verdict.factory.engine import VERSION, WAIT
from verdict.factory.spec import Spec, SpecError
from verdict.prices.calendars import month_ended

FOLDER = panels.FOLDER / "sweeps"
CHUNK = 65536


def _simulate(opened, close, order, ranked, tests, filters, leave, dead, atr, raw, rebalance, on, parked, hold, size, keep_rank, reweight, refill, stop, trail, longest,
              cooldown, buy_cost, sell_cost, park_cost, first):
    """engine._simulate with its loops over all shares replaced by `live`, the ones held or waiting. The score comes as `order`: the
    shares of each day best first, `ranked` of them, of which those failing a filter take no place."""
    days, shares = close.shape
    quantity, paid, peak, floor, last = np.zeros(shares), np.zeros(shares), np.zeros(shares), np.zeros(shares), np.zeros(shares)
    since, barred, asked, place = np.zeros(shares, np.int64), np.full(shares, -1), np.zeros(shares, np.int64), np.zeros(shares, np.int64)
    goal, chosen = np.full(shares, np.nan), np.zeros(shares, np.bool_)
    live, n, listed, passed = np.zeros(shares, np.int64), 0, np.zeros(shares, np.bool_), np.zeros(shares, np.int64)
    idle, turnover, total = 1.0, 0.0, 1.0
    values, count, invested = np.zeros(days - first), np.zeros(days - first), np.zeros(days - first)
    for t in range(first - 1, days):
        if t >= first:
            idle *= 1 + parked[t]
            worth = idle
            for i in live[:n]:
                if quantity[i] > 0:
                    worth += quantity[i] * (opened[t, i] if opened[t, i] > 0 else last[i])
            need = 0.0
            for i in live[:n]:
                if goal[i] == goal[i]:
                    price = opened[t, i]
                    if not price > 0:
                        if quantity[i] == 0:
                            asked[i] += 1
                            if asked[i] >= WAIT:
                                goal[i] = np.nan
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
            for i in live[:n]:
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
            for i in live[:n]:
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
        for i in live[:n]:
            if quantity[i] > 0:
                if goal[i] == goal[i] and goal[i] == 0:
                    continue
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
                goal[i] = np.nan
        fresh = rebalance[t] or (t > 0 and on[t - 1] <= 0) or t == first - 1
        if on[t] > 0 and (fresh or (refill and held < hold)):
            for i in live[:n]:
                if quantity[i] == 0:
                    goal[i] = np.nan
                place[i], chosen[i] = shares, False
            good = 0
            for i in order[t, :ranked[t]]:
                ok = True
                for q in filters:
                    if q >= 0 and not tests[q, t, i]:
                        ok = False
                        break
                if ok:
                    place[i], passed[good] = good, i
                    good += 1
            filled = 0
            for i in live[:n]:
                if quantity[i] > 0 and not (goal[i] == 0.0):
                    if not fresh or place[i] < keep_rank:
                        chosen[i] = True
                        filled += 1
                    else:
                        goal[i] = 0.0
            while filled > hold:
                worst = -1
                for i in live[:n]:
                    if chosen[i] and (worst < 0 or place[i] > place[worst]):
                        worst = i
                chosen[worst] = False
                goal[worst] = 0.0
                filled -= 1
            before = n
            for i in passed[:good]:
                if filled >= hold:
                    break
                if not chosen[i] and quantity[i] == 0 and barred[i] < t and not dead[t, i]:
                    chosen[i] = True
                    filled += 1
                    goal[i], asked[i] = on[t] * size, 0
                    if not listed[i]:
                        day = t
                        while day >= first and not close[day, i] > 0:
                            day -= 1
                        last[i], listed[i], live[n] = close[day, i], True, i
                        n += 1
            if n > before:
                live[:n].sort()  # sums run in the order of the shares, as in factory/engine.py
            if fresh and (reweight or on[t] != on[t - 1]):
                weigh = 0.0
                for i in live[:n]:
                    if chosen[i] and raw[t, i] > 0:
                        weigh += raw[t, i]
                for i in live[:n]:
                    if chosen[i]:
                        goal[i] = on[t] * size if not weigh > 0 else (on[t] * filled * size * raw[t, i] / weigh if raw[t, i] > 0 else 0.0)
        kept = 0
        for i in live[:n]:
            if quantity[i] > 0 or goal[i] == goal[i]:
                live[kept] = i
                kept += 1
            else:
                listed[i] = chosen[i] = False
        n = kept
    return values, count, invested, turnover / 2 / (len(values) / 252)


@functools.cache
def _kernel():
    import numba as nb
    simulate = nb.njit(nogil=True)(_simulate)

    @nb.njit(parallel=True, nogil=True)
    def many(opened, close, dead, orders, ranked, tests, leaves, ends, markets, parked, swings, raws, use, filters, numbers, switches, month_end, buy, sell, park, first):
        monthly = np.zeros((len(use), len(month_end)), np.float32)
        for k in nb.prange(len(use)):
            s, leave, end, market, idle, swing, raw = use[k]
            hold, size, keep, stop, longest, cooldown, trail = numbers[k]
            values = simulate(opened, close, orders[s], ranked[s], tests, filters[k], leaves[leave], dead, swings[swing], raws[raw], ends[end], markets[market], parked[idle],
                              int(hold), size, int(keep), switches[k, 0], switches[k, 1], stop, trail, int(longest), int(cooldown), buy, sell, park[idle], first)[0]
            for q in range(len(month_end)):
                monthly[k, q] = values[month_end[q]]
        return monthly
    return many


@functools.cache
def _sorter():
    import numba as nb

    @nb.njit(parallel=True, nogil=True)
    def sort(score, days):
        order, ranked = np.zeros(score.shape, np.int16), np.zeros(len(score), np.int64)
        for t in nb.prange(len(score)):
            if days[t]:
                ok = np.flatnonzero(np.isfinite(score[t]))
                ranked[t] = len(ok)
                order[t, :len(ok)] = ok[np.argsort(-score[t][ok], kind="mergesort")]
        return order, ranked
    return sort


@functools.lru_cache(maxsize=128)
def _order(universe: str, score: str, days: bytes) -> tuple[np.ndarray, np.ndarray]:
    """The members of each of those days, best first, and how many have a score."""
    p = panels.load(universe)
    member = np.asarray(p.member)
    return _sorter()(np.where(member, np.broadcast_to(study.formulas(universe)(score), member.shape), np.nan), np.frombuffer(days, bool))


def _rows(spec: Spec, settings: list[tuple[int, ...]]) -> tuple:
    """What each setting uses, as places in `tables`, and its numbers."""
    tables: dict[str, dict] = {name: {} for name in ("score", "test", "leave", "end", "market", "parked", "swing", "raw")}

    def at(table: str, key) -> int:
        return tables[table].setdefault(key, len(tables[table]))
    use, filters, numbers, switches = [], [], [], []
    for setting in settings:
        plan = spec.plan(setting)
        if plan.reweight == 2:
            raise SpecError(f'{spec.key}: reweight = "changes" is known to factory/engine.py alone')
        use.append((at("score", plan.score), at("leave", plan.when), at("end", plan.rebalance), at("market", (plan.market, plan.check, plan.rebalance)), at("parked", plan.parked),
                    at("swing", plan.distance if plan.trail else None), at("raw", plan.weight)))
        filters.append([at("test", t) for t in plan.filters])
        numbers.append((plan.hold, plan.size, plan.stays, plan.stop, plan.longest, plan.cooldown, plan.trail))
        switches.append((plan.reweight, plan.refill))
    widest = max(map(len, filters))
    return tables, np.array(use, np.int64), np.array([row + [-1] * (widest - len(row)) for row in filters], np.int64).reshape(len(filters), widest), np.array(numbers, np.float64), np.array(switches, bool)


def month_ends(days: pd.DatetimeIndex) -> np.ndarray:
    """The place of the last of these days in every month that is over."""
    places = np.append(np.flatnonzero(days.month[1:] != days.month[:-1]), len(days) - 1)
    return places if month_ended(days[-1].date()).month == days[-1].month else places[:-1]


def run(spec: Spec, say=lambda done, of: None) -> dict[str, np.ndarray]:
    """What the money became by the end of each month, for every setting the file allows, in the order of its grid."""
    if spec.plan().after != (0,):
        raise SpecError(f"{spec.key}: a sweep decides on one day only; `after` is known to factory/engine.py alone")
    universe, settings = spec.doc["universe"], spec.grid()
    days = panels.load(universe).days[panels.load(universe).first:]
    last = month_ends(days)
    return {"settings": np.array(settings, np.int8), "monthly": _fast(universe, _rows(spec, settings), last, say), "months": np.array([f"{d:%Y-%m-%d}" for d in days[last]])}


def _fast(universe: str, rows: tuple, month_end: np.ndarray, say) -> np.ndarray:
    import numba
    numba.set_num_threads(max(1, (os.cpu_count() or 2) - 2))
    p, f = panels.load(universe), study.formulas(universe)
    shape = p.member.shape
    tables, use, filters, numbers, switches = rows
    ends = np.stack([study.ends(universe, t) for t in tables["end"]])
    markets = np.stack([study.market_on(_Asked(universe, *key), shape[0]) for key in tables["market"]])
    asked = ends.any(axis=0) | switches[:, 1].any()  # the days a setting may look at its score
    asked[p.first - 1] = True
    asked[1:] |= ((markets[:, :-1] <= 0) & (markets[:, 1:] > 0)).any(axis=0)
    orders, ranked = (np.stack(own) for own in zip(*(_order(universe, t, asked.tobytes()) for t in tables["score"])))
    tests = np.stack([np.broadcast_to(f.test(t), shape) for t in tables["test"]]) if tables["test"] else np.ones((1, *shape), bool)
    leaves = np.stack([np.broadcast_to(f.test(t), shape) if t else np.zeros(shape, bool) for t in tables["leave"]])
    parked = np.stack([np.asarray(p.parked[t]) for t in tables["parked"]])
    swings = np.stack([np.zeros(shape) if n is None else study.in_won(p, f(n)) for n in tables["swing"]])
    raws = np.stack([np.full(shape, np.nan) if t is None else np.broadcast_to(f(t), shape).astype(np.float64) for t in tables["raw"]])
    park = np.array([0.0 if t == "cash" else costs.BASE.park for t in tables["parked"]])
    done = []
    for k in range(0, len(use), CHUNK):
        cut = slice(k, k + CHUNK)
        done.append(_kernel()(np.asarray(p.trade_open), np.asarray(p.trade_close), np.asarray(p.dead), orders, ranked, tests, leaves, ends, markets, parked, swings, raws,
                              use[cut], filters[cut], numbers[cut], switches[cut], month_end, costs.BASE.buy, costs.BASE.sell, park, p.first))
        say(min(k + CHUNK, len(use)), len(use))
    return np.concatenate(done)


class _Asked:
    """What study.market_on reads of a plan."""
    def __init__(self, universe, market, check, rebalance):
        self.universe, self.market, self.check, self.rebalance = universe, market, check, rebalance


def kept(spec: Spec, say=lambda done, of: None) -> dict[str, np.ndarray]:
    """The sweep of this file: the one on disk if the file, the prices with the costs and the engine are still the same, else a new one."""
    path = FOLDER / f"{spec.key}.npz"
    made = np.array([json.dumps({k: v for k, v in spec.doc.items() if k not in ("name", "source", "idea", "note")}, ensure_ascii=False), panels.load(spec.doc["universe"]).id, str(VERSION)])
    if path.exists():
        with np.load(path) as stored:
            if np.array_equal(stored["made"], made):
                return dict(stored)
    found = {**run(spec, say), "made": made}
    FOLDER.mkdir(parents=True, exist_ok=True)
    np.savez(path.with_suffix(".tmp.npz"), **found)
    os.replace(path.with_suffix(".tmp.npz"), path)
    return found


def monthly_gaps(monthly: np.ndarray, index: np.ndarray) -> np.ndarray:
    """Log return of each month less the index's: settings by months. In pieces: a million settings in double precision would take ten gigabytes."""
    gaps = np.empty(monthly.shape, np.float32)
    for k in range(0, len(gaps), CHUNK):
        gaps[k:k + CHUNK] = np.diff(np.log(monthly[k:k + CHUNK].astype(np.float64)), axis=1, prepend=0.0) - index
    return gaps
