"""Every setting of one file, however many: the engine of engine.py inside one compiled loop over settings.

A million settings share a few hundred formulas, so each formula is computed once and a setting is a row of numbers
saying which ones it uses. What comes back per setting is its value at each month end, its deepest fall and how it was
held; that is enough for every table below and small enough to keep (cache/factory/sweeps).

Reading a sweep. Written before the first one was run, 2026-12-23:

    parts     what each choice is worth: the mean gap to the index of all settings with it. All else is balanced, because
              nothing was left out.
    rule      for every axis the choice whose settings did best on the first SEEN of the months. One setting, made of
              choices that helped across hundreds of thousands of others, not the best setting.
    checks    that rule on the later months, and on a list of other years no search has looked at (OLD).
    best      the single best settings of the first months, on the same later months: what trusting the top would have cost.
"""
from __future__ import annotations

import functools
import os

import numpy as np
import pandas as pd

from backtest import costs

from . import panel as panels
from .engine import _simulate
from .spec import Spec
from .study import SEEN, _ends, _formulas, _market, _won

FOLDER = panels.FOLDER / "sweeps"
OLD = {"REPORTS": "REPORTS_OLD"}
CHUNK = 65536
TOP = 0.001  # the best thousandth, for `best`


@functools.cache
def _kernel():
    import numba as nb
    simulate = nb.njit(nogil=True)(_simulate)

    @nb.njit(parallel=True, nogil=True)
    def many(opened, close, dead, scores, tests, leaves, ends, markets, parked, swings, raws, use, filters, numbers, switches, month_end, buy, sell, park, first):
        n, days, shares = len(use), close.shape[0], close.shape[1]
        monthly = np.zeros((n, len(month_end)), np.float32)
        held = np.zeros((n, 4), np.float32)
        for k in nb.prange(n):
            s, leave, end, market, idle, swing, raw = use[k]
            rebalance, on, refill = ends[end], markets[market], switches[k, 1]
            score = np.full((days, shares), np.nan)
            for t in range(first - 1, days):
                if refill or rebalance[t] or t == first - 1 or (t > 0 and on[t - 1] <= 0):  # the days the engine may look
                    for i in range(shares):
                        ok = True
                        for q in filters[k]:
                            if q >= 0 and not tests[q, t, i]:
                                ok = False
                                break
                        if ok:
                            score[t, i] = scores[s, t, i]
            hold, size, keep, stop, longest, cooldown, trail = numbers[k]
            values, count, invested, turnover = simulate(opened, close, score, leaves[leave], dead, swings[swing], raws[raw], rebalance, on, parked[idle], int(hold), size, int(keep), switches[k, 0], refill,
                                                         stop, trail, int(longest), int(cooldown), buy, sell, park[idle], first)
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


def run(spec: Spec, universe: str, settings: list[tuple[int, ...]] | None = None, say=lambda done, of: None) -> dict[str, np.ndarray]:
    """Monthly values and holdings of every setting, in the order of `settings` (all that are allowed unless given)."""
    import numba
    numba.set_num_threads(max(1, (os.cpu_count() or 2) - 2))
    settings = settings or spec.grid()
    p, f = panels.load(universe), _formulas(universe)
    shape = p.member.shape
    tables: dict[str, dict] = {name: {} for name in ("score", "test", "leave", "end", "market", "parked", "swing", "raw")}

    def at(table: str, key) -> int:
        return tables[table].setdefault(key, len(tables[table]))
    use, filters, numbers, switches = [], [], [], []
    for setting in settings:
        plan = spec.plan(setting)
        use.append((at("score", plan.score), at("leave", plan.when), at("end", plan.rebalance), at("market", (plan.market, plan.check, plan.rebalance)), at("parked", plan.parked),
                    at("swing", plan.atr if plan.trail else None), at("raw", plan.weight)))
        filters.append([at("test", t) for t in plan.filters])
        numbers.append((plan.hold, plan.size, max(plan.hold, round(plan.hold * plan.keep)), plan.stop, plan.longest, plan.cooldown, plan.trail))
        switches.append((plan.reweight, plan.refill))
    widest = max(map(len, filters))
    filters = np.array([row + [-1] * (widest - len(row)) for row in filters], np.int64)
    use, numbers, switches = np.array(use, np.int64), np.array(numbers, np.float64), np.array(switches, bool)
    texts = sorted(tables["score"])  # in one order whoever asks, so that runs in a row share the largest table
    use[:, 0] = np.array([texts.index(t) for t in tables["score"]])[use[:, 0]]
    scores = _scores(universe, tuple(texts))
    tests = np.stack([np.broadcast_to(f.test(t), shape) for t in tables["test"]]) if tables["test"] else np.ones((1, *shape), bool)
    leaves = np.stack([np.broadcast_to(f.test(t), shape) if t else np.zeros(shape, bool) for t in tables["leave"]])
    ends = np.stack([_ends(universe, t) for t in tables["end"]])
    markets = np.stack([_market(_Asked(universe, *key), shape[0]) for key in tables["market"]])
    parked = np.stack([np.asarray(p.parked[t]) for t in tables["parked"]])
    swings = np.stack([np.zeros(shape) if n is None else _won(p, f(f"atr({n})")) for n in tables["swing"]])
    raws = np.stack([np.full(shape, np.nan) if t is None else np.broadcast_to(f(t), shape).astype(np.float64) for t in tables["raw"]])
    park = np.array([0.0 if t == "cash" else costs.BASE.park for t in tables["parked"]])
    days = p.days[p.first:]
    month_end = np.append(np.flatnonzero(days.month[1:] != days.month[:-1]), len(days) - 1)
    monthly, held = [], []
    for k in range(0, len(settings), CHUNK):
        cut = slice(k, k + CHUNK)
        m, h = _kernel()(np.asarray(p.trade_open), np.asarray(p.trade_close), np.asarray(p.dead), scores, tests, leaves, ends, markets, parked, swings, raws,
                         use[cut], filters[cut], numbers[cut], switches[cut], month_end, costs.BASE.buy, costs.BASE.sell, park, p.first)
        monthly.append(m)
        held.append(h)
        say(min(k + CHUNK, len(settings)), len(settings))
    bench = np.asarray(p.bench)
    return {"settings": np.array(settings, np.int8), "monthly": np.concatenate(monthly), "held": np.concatenate(held),
            "index": bench[p.first:][month_end] / bench[p.first - 1], "months": np.array([f"{d:%Y-%m-%d}" for d in days[month_end]])}


@functools.lru_cache(maxsize=4)
def _scores(universe: str, texts: tuple[str, ...]) -> np.ndarray:
    p, f = panels.load(universe), _formulas(universe)
    member = np.asarray(p.member)
    return np.stack([np.where(member, np.broadcast_to(f(t), member.shape), np.nan) for t in texts])


class _Asked:
    """What study._market reads of a plan."""
    def __init__(self, universe, market, check, rebalance):
        self.universe, self.market, self.check, self.rebalance = universe, market, check, rebalance


def save(spec: Spec, universe: str, found: dict[str, np.ndarray]) -> None:
    FOLDER.mkdir(parents=True, exist_ok=True)
    np.savez(FOLDER / f"{spec.key}-{universe}.tmp.npz", **found)
    os.replace(FOLDER / f"{spec.key}-{universe}.tmp.npz", FOLDER / f"{spec.key}-{universe}.npz")


def total() -> int:
    """Settings in every sweep on disk, each list counted."""
    count = 0
    for path in FOLDER.glob("*.npz"):
        with np.load(path) as found:
            count += len(found["held"])
    return count


# ── Reading ──────────────────────────────────────────────────────────────────

def _gaps(found: dict[str, np.ndarray]) -> np.ndarray:
    """Monthly log gap to the index: settings by months."""
    own = np.diff(np.log(found["monthly"].astype(np.float64)), axis=1, prepend=0.0)
    own[:, 0] = np.log(found["monthly"][:, 0])
    return (own - np.diff(np.log(found["index"]), prepend=0.0)).astype(np.float32)


def read(spec: Spec) -> dict:
    """The tables described at the top, from the sweeps on disk."""
    from .study import measure, run as one
    universe = spec.doc["universe"]
    new, old = (dict(np.load(FOLDER / f"{spec.key}-{u}.npz")) for u in (universe, OLD[universe]))
    settings, limits = new["settings"], spec.limits
    assert np.array_equal(settings, old["settings"])
    gaps, before = _gaps(new), _gaps(old)
    cut = int(gaps.shape[1] * SEEN)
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
            plan = _swap(spec.plan(tuple(int(i) for i in setting)), u)
            p, r = panels.load(u), one(plan)
            days, bench = p.days[p.first:], np.asarray(p.bench)[p.first:] / np.asarray(p.bench)[p.first - 1]
            split = int(np.searchsorted(days, pd.Timestamp(str(new["months"][cut - 1])), side="right"))
            spans = {"seen": (0, split), "later": (split, None), "all": (0, None)} if name == "new" else {"old": (0, None)}
            out |= {w: measure(r["values"], bench, days, *s) for w, s in spans.items()}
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


def _swap(plan, universe: str):
    import dataclasses
    return dataclasses.replace(plan, universe=universe)
