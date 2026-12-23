"""Every setting of one file, however many: the rules of factory/engine.py inside one compiled loop over settings.

A million settings share a few hundred formulas, so each formula is computed once and a setting is a row of numbers
saying which ones it uses. A score's order is sorted once for every setting that uses it, and a day costs only the shares
held or waiting. factory/engine.py stays the reference: tests/test_factory.py holds the two to the same bits, and what this one does
not know (parts decided on different days) is run by it. What comes back per setting is its value at each month end, its
deepest fall and how it was held; that is enough for every table below and small enough to keep (cache/factory/sweeps).

Reading a sweep. Written before the first one was run, 2026-12-23:

    parts     what each choice is worth: the mean gap to the index of all settings with it. All else is balanced, because
              nothing was left out.
    rule      for every axis the choice whose settings did best on the first SEEN of the months. One setting, made of
              choices that helped across hundreds of thousands of others, not the best setting.
    checks    that rule on the later months, and on a list of other years no search has looked at (OLD).
    best      the single best settings of the first months, on the same later months: what trusting the top would have cost.
"""
from __future__ import annotations

import dataclasses
import functools
import json
import os
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

from verdict.backtest import costs
from verdict.factory import panel as panels, study
from verdict.factory.engine import VERSION, WAIT
from verdict.factory.spec import Spec

FOLDER = panels.FOLDER / "sweeps"
OLD = {"REPORTS": "REPORTS_OLD"}
CHUNK = 65536
TOP = 0.001  # the best thousandth, for `best`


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
            part = min(1.0, idle / need) if need > 0 else 0.0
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
        n = len(use)
        monthly, held = np.zeros((n, len(month_end)), np.float32), np.zeros((n, 4), np.float32)
        for k in nb.prange(n):
            s, leave, end, market, idle, swing, raw = use[k]
            hold, size, keep, stop, longest, cooldown, trail = numbers[k]
            values, count, invested, turnover = simulate(opened, close, orders[s], ranked[s], tests, filters[k], leaves[leave], dead, swings[swing], raws[raw], ends[end], markets[market], parked[idle],
                                                         int(hold), size, int(keep), switches[k, 0], switches[k, 1], stop, trail, int(longest), int(cooldown), buy, sell, park[idle], first)
            peak, fall, names, some = 1.0, 0.0, 0.0, 0
            for t in range(len(values)):
                peak = max(peak, values[t])
                fall = min(fall, values[t] / peak - 1)
                if count[t] > 0:
                    names, some = names + count[t], some + 1
            for q in range(len(month_end)):
                monthly[k, q] = values[month_end[q]]
            held[k] = (100 * fall, names / max(some, 1), 100 * invested.mean(), 100 * turnover)
        return monthly, held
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
    """What each setting uses, as places in `tables`, and its numbers. The same for every list of shares."""
    tables: dict[str, dict] = {name: {} for name in ("score", "test", "leave", "end", "market", "parked", "swing", "raw")}

    def at(table: str, key) -> int:
        return tables[table].setdefault(key, len(tables[table]))
    use, filters, numbers, switches = [], [], [], []
    for setting in settings:
        plan = spec.plan(setting)
        use.append((at("score", plan.score), at("leave", plan.when), at("end", plan.rebalance), at("market", (plan.market, plan.check, plan.rebalance)), at("parked", plan.parked),
                    at("swing", plan.distance if plan.trail else None), at("raw", plan.weight)))
        filters.append([at("test", t) for t in plan.filters])
        numbers.append((plan.hold, plan.size, max(plan.hold, round(plan.hold * plan.keep)), plan.stop, plan.longest, plan.cooldown, plan.trail))
        switches.append((plan.reweight, plan.refill))
    widest = max(map(len, filters))
    return tables, np.array(use, np.int64), np.array([row + [-1] * (widest - len(row)) for row in filters], np.int64).reshape(len(filters), widest), np.array(numbers, np.float64), np.array(switches, bool)


@functools.lru_cache(maxsize=1)
def _whole(doc: str) -> tuple:
    """Every setting of a file: read once for the two lists of years."""
    spec = Spec("", json.loads(doc))
    settings = spec.grid()
    return settings, _rows(spec, settings)


def run(spec: Spec, universe: str, settings: list[tuple[int, ...]] | None = None, say=lambda done, of: None) -> dict[str, np.ndarray]:
    """Monthly values and holdings of every setting, in the order of `settings` (all that are allowed unless given)."""
    p = panels.load(universe)
    days = p.days[p.first:]
    month_end = np.append(np.flatnonzero(days.month[1:] != days.month[:-1]), len(days) - 1)
    settings, rows = (settings, None) if settings else _whole(json.dumps(spec.doc))
    if spec.plan().after != (0,):
        monthly, held = _reference(spec, universe, settings, month_end)
    else:
        monthly, held = _fast(universe, rows or _rows(spec, settings), month_end, say)
    bench = np.asarray(p.bench)
    return {"settings": np.array(settings, np.int8), "monthly": monthly, "held": held,
            "index": bench[p.first:][month_end] / bench[p.first - 1], "months": np.array([f"{d:%Y-%m-%d}" for d in days[month_end]]), "made": _made(spec, universe)}


def _fast(universe: str, rows: tuple, month_end: np.ndarray, say) -> tuple[np.ndarray, np.ndarray]:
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
    monthly, held = (np.concatenate(part) for part in zip(*done))
    return monthly, held


def _reference(spec: Spec, universe: str, settings: list[tuple[int, ...]], month_end: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The same from factory/engine.py, one setting at a time."""
    def each(setting) -> tuple:
        r = study.run(on_universe(spec.plan(setting), universe))
        fall = (r["values"] / np.maximum.accumulate(np.maximum(r["values"], 1.0)) - 1).min()
        return r["values"][month_end], (100 * min(fall, 0.0), r["count"], r["invested"], r["turnover"])
    with ThreadPoolExecutor(max(1, (os.cpu_count() or 2) - 2)) as pool:
        monthly, held = zip(*pool.map(each, settings))
    return np.array(monthly, np.float32), np.array(held, np.float32)


class _Asked:
    """What study._market reads of a plan."""
    def __init__(self, universe, market, check, rebalance):
        self.universe, self.market, self.check, self.rebalance = universe, market, check, rebalance


# ── Kept on disk ─────────────────────────────────────────────────────────────

def _made(spec: Spec, universe: str) -> np.ndarray:
    """What a sweep came from: the file, the arrays with the costs, and the engine."""
    return np.array([json.dumps({k: v for k, v in spec.doc.items() if k not in ("name", "source", "idea", "note")}, ensure_ascii=False), panels.load(universe).id, str(VERSION)])


def save(spec: Spec, universe: str, found: dict[str, np.ndarray]) -> None:
    FOLDER.mkdir(parents=True, exist_ok=True)
    np.savez(FOLDER / f"{spec.key}-{universe}.tmp.npz", **found)
    os.replace(FOLDER / f"{spec.key}-{universe}.tmp.npz", FOLDER / f"{spec.key}-{universe}.npz")


def kept(spec: Spec, universe: str) -> dict[str, np.ndarray]:
    """The sweep on disk, if it is one of this file on these prices."""
    with np.load(FOLDER / f"{spec.key}-{universe}.npz") as stored:
        found = dict(stored)
    if not np.array_equal(found.get("made"), _made(spec, universe)):
        raise ValueError(f"the sweep of {spec.key} on {universe} came from another file, other prices or another engine; run: uv run va factory sweep {spec.key}")
    return found


def total() -> int:
    """Settings in every sweep on disk, each list counted."""
    count = 0
    for path in FOLDER.glob("*.npz"):
        with np.load(path) as found:
            count += len(found["held"])
    return count


# ── Reading ──────────────────────────────────────────────────────────────────

def monthly_gaps(found: dict[str, np.ndarray]) -> np.ndarray:
    """Monthly log gap to the index: settings by months."""
    own = np.diff(np.log(found["monthly"].astype(np.float64)), axis=1, prepend=0.0)
    own[:, 0] = np.log(found["monthly"][:, 0])
    return (own - np.diff(np.log(found["index"]), prepend=0.0)).astype(np.float32)


def read(spec: Spec) -> dict:
    """The tables described at the top, from the sweeps on disk."""
    universe = spec.doc["universe"]
    new, old = (kept(spec, u) for u in (universe, OLD[universe]))
    settings, limits = new["settings"], spec.limits
    assert np.array_equal(settings, old["settings"])
    gaps, before = monthly_gaps(new), monthly_gaps(old)
    cut = int(gaps.shape[1] * study.SEEN)
    windows = {"seen": 1200 * gaps[:, :cut].mean(axis=1), "later": 1200 * gaps[:, cut:].mean(axis=1), "old": 1200 * before.mean(axis=1)}
    axes = list(spec.axes.items())
    parts, rule = [], []
    for axis, (path, values) in enumerate(axes):
        rows = [settings[:, axis] == i for i in range(len(values))]
        middle = {w: [float(g[r].mean()) for r in rows] for w, g in windows.items()}
        rule.append(int(np.argmax(middle["seen"])))
        parts += [{"part": path, "value": v, "n": int(rows[i].sum()), "chosen": i == rule[-1], **{w: m[i] - float(np.mean(m)) for w, m in middle.items()}} for i, v in enumerate(values)]
    rule = tuple(rule)
    signals = [k for k, (path, _) in enumerate(axes) if path in limits["some"]]
    helped = [k for k in signals if rule[k]]
    lit = settings[:, signals].sum(axis=1)
    good = settings[:, helped].sum(axis=1) if helped else np.zeros(len(settings), int)

    def group(rows: np.ndarray) -> dict:
        return {"n": int(rows.sum()), **{w: float(g[rows].mean()) for w, g in windows.items()}}
    valid = (new["held"][:, 2] >= limits["invested"]) & (new["held"][:, 1] >= limits["names"])
    order = np.argsort(-np.where(valid, windows["seen"], -np.inf))
    top = order[: max(1, int(TOP * valid.sum()))]
    at = int(np.flatnonzero((settings == np.array(rule, np.int8)).all(axis=1))[0]) if spec.allowed(rule) else None

    def held(setting) -> dict:
        out = {}
        for name, u in (("new", universe), ("old", OLD[universe])):
            plan = on_universe(spec.plan(tuple(int(i) for i in setting)), u)
            p, r = panels.load(u), study.run(plan)
            days, bench = p.days[p.first:], np.asarray(p.bench)[p.first:] / np.asarray(p.bench)[p.first - 1]
            split = int(np.searchsorted(days, pd.Timestamp(str(new["months"][cut - 1])), side="right"))
            spans = {"seen": (0, split), "later": (split, None), "all": (0, None)} if name == "new" else {"old": (0, None)}
            out |= {w: study.measure(r["values"], bench, days, *s) for w, s in spans.items()}
            out[f"{name}_held"] = {k: r[k] for k in ("count", "invested", "turnover")}
        return {"setting": spec.say(tuple(int(i) for i in setting)), **out}
    return {
        "key": spec.key, "settings": len(settings), "tests": len(settings) * 2, "valid": int(valid.sum()),
        "periods": {"seen": [str(new["months"][0])[:7], str(new["months"][cut - 1])[:7]], "later": [str(new["months"][cut])[:7], str(new["months"][-1])[:7]], "old": [str(old["months"][0])[:7], str(old["months"][-1])[:7]]},
        "beat": {w: 100 * float((g > 0).mean()) for w, g in windows.items()}, "average": {w: float(g.mean()) for w, g in windows.items()},
        "agree": {w: float(np.corrcoef(windows["seen"], windows[w])[0, 1]) for w in ("later", "old")},
        "parts": parts,
        "bundles": [{"signals": int(k), **group(lit == k)} for k in range(1, len(signals) + 1)],
        "good": [{"signals": int(k), **group((good == k) & (lit == k))} for k in range(1, len(helped) + 1)],
        "top": {**group(np.isin(np.arange(len(settings)), top)), "best": held(settings[order[0]])},
        "rule": None if at is None else {**held(rule), "rank": {w: 100 * float((g > g[at]).mean()) for w, g in windows.items()}},
    }


def on_universe(plan, universe: str):
    return dataclasses.replace(plan, universe=universe)
