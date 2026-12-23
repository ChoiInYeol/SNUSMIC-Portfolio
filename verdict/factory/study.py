"""Run a strategy file, look for the region where it works, and judge it by rules written before any run.

1. signal     does the score say anything by itself? Monthly rank correlation with the next month's return, and the
              yearly return of each fifth of the list, before any cost or exit.
2. search     every setting when there are at most FULL of them. Otherwise RANDOM settings drawn evenly (they show what
              each part is worth) and as many again proposed by Optuna from the ones that did well.
              Settings are scored on the first SEEN of the days only.
3. region     the best settings are not taken as they are: each is scored with its one-step neighbours, and the highest
              such mean is the choice. A lucky spike loses to a plateau.
4. later      the choice, and all its neighbours, on the days the search never saw.
5. judge      GATES. Passing says "worth following with paper money", never "proven".

Every setting ever tried goes into cache/factory/ledger.parquet, because the bar for luck rises with their number.
"""
from __future__ import annotations

import datetime as dt
import functools
import hashlib
import os
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd

from verdict.backtest import costs
from verdict.backtest.config import CASH_YIELD_DAILY
from verdict.factory import panel as panels
from verdict.factory.engine import VERSION, engine
from verdict.factory.expr import FormulaError, Formulas
from verdict.factory.spec import Plan, Spec, text

FULL, RANDOM, BATCH = 6000, 2000, 64
SEEN = 0.6
SHORTLIST = 25
SEED = 7
LEDGER = panels.FOLDER / "ledger.parquet"
GATES = {"signal": 2.0,       # t of the monthly rank correlation, over all days
         "later": 0.0,        # yearly gap to the index after the search window
         "neighbours": 80.0,  # % of one-step neighbours above the index in that later window
         "walk": 0.0,         # yearly gap when each year's setting is chosen on the years before
         "sure": 3.0}         # t of the monthly gap over all days; 3, not 2, because many settings are tried
CACHE_BYTES = 8e9
WORST = -9.0


@functools.cache
def _formulas(universe: str) -> Formulas:
    p = panels.load(universe)
    fields = {k: np.asarray(v) for k, v in p.fields.items()}
    return Formulas(fields, np.asarray(p.member), keep=int(CACHE_BYTES / (p.member.size * 8)))


@functools.cache
def _ends(universe: str, every: str, after: int = 0) -> np.ndarray:
    """The closes that decide: a period's last Korean session, as on the live list, or `after` sessions later."""
    days = panels.load(universe).days
    if every == "daily":
        return np.ones(len(days), bool)
    at = np.arange(len(days))
    if universe.startswith("REPORTS"):  # its days are both countries', and the American ones go on after Seoul's year ends
        from verdict.backtest.warehouse import load_kospi
        at = np.flatnonzero(days.isin(load_kospi().index))
    period = days[at].to_period({"weekly": "W", "monthly": "M", "quarterly": "Q"}[every])
    ends = np.flatnonzero(period[1:] != period[:-1]) + after  # the running period is not over
    out = np.zeros(len(days), bool)
    out[at[ends[ends < len(at)]]] = True
    return out


def _market(plan: Plan, days: int, after: int = 0) -> np.ndarray:
    if plan.market is None:
        return np.ones(days)
    on = _formulas(plan.universe)(plan.market)
    if on.shape[1] != 1:
        raise FormulaError(f"[market] must be about the index, not each share: {plan.market}")
    on = np.clip(np.nan_to_num(on[:, 0].astype(np.float64)), 0, 1)
    if plan.check == "rebalance":
        at = np.flatnonzero(_ends(plan.universe, plan.rebalance, after))
        last = np.searchsorted(at, np.arange(days), side="right") - 1
        on = np.where(last >= 0, on[at[np.maximum(last, 0)]], 0.0)
    return on


def run(plan: Plan) -> dict:
    """Daily values from the first day on, with how the money was held."""
    p, f = panels.load(plan.universe), _formulas(plan.universe)
    score = np.broadcast_to(f(plan.score), p.member.shape)
    ok = np.asarray(p.member)
    for test in plan.filters:
        ok = ok & f.test(test)
    score = np.where(ok, score, np.nan)
    shape = score.shape
    leave = np.broadcast_to(f.test(plan.when), shape) if plan.when else np.zeros(shape, bool)
    atr = _won(p, f(plan.distance)) if plan.trail else np.zeros(shape)
    raw = np.broadcast_to(f(plan.weight), shape) if plan.weight else np.full(shape, np.nan)
    values, count, invested, turnover = _parts([engine()(
        np.asarray(p.trade_open), np.asarray(p.trade_close), score, np.ascontiguousarray(leave), np.asarray(p.dead), np.ascontiguousarray(atr),
        np.ascontiguousarray(raw).astype(np.float64), _ends(plan.universe, plan.rebalance, after), _market(plan, shape[0], after), np.asarray(p.parked[plan.parked]),
        plan.hold, plan.size, max(plan.hold, round(plan.hold * plan.keep)), plan.reweight, plan.refill, plan.stop, plan.trail, plan.longest, plan.cooldown,
        costs.BASE.buy, costs.BASE.sell, 0.0 if plan.parked == "cash" else costs.BASE.park, p.first) for after in plan.after], p.days[p.first:])
    held = count[count > 0]
    return {"values": values, "count": float(held.mean()) if len(held) else 0.0, "invested": 100 * float(invested.mean()), "turnover": 100 * turnover,
            "exposure": invested, "parked": plan.parked}


def _parts(runs: list[tuple], days: pd.DatetimeIndex) -> tuple:
    """Equal parts of the money that run side by side and are made equal again each new year."""
    if len(runs) == 1:
        return runs[0]
    values, counts, invested = (np.array([r[k] for r in runs]) for k in range(3))
    moves = values / np.concatenate([np.ones((len(runs), 1)), values[:, :-1]], axis=1)
    part, total, exposure = np.full(len(runs), 1 / len(runs)), np.empty(len(days)), np.empty(len(days))
    for t in range(len(days)):
        if t and days[t].year != days[t - 1].year:
            part[:] = part.sum() / len(part)
        part *= moves[:, t]
        total[t] = part.sum()
        exposure[t] = part @ invested[:, t] / total[t]
    return total, counts.max(axis=0), exposure, float(np.mean([r[3] for r in runs]))


def _won(p: panels.Panel, own: np.ndarray) -> np.ndarray:
    """A distance in the share's own currency, in the currency it is traded in here."""
    return own * np.asarray(p.trade_close) / np.asarray(p.fields["close"])


# ── Measures ─────────────────────────────────────────────────────────────────

def _bench(universe: str) -> tuple[pd.DatetimeIndex, np.ndarray]:
    p = panels.load(universe)
    b = np.asarray(p.bench)
    return p.days[p.first:], b[p.first:] / b[p.first - 1]


def measure(values: np.ndarray, bench: np.ndarray, days: pd.DatetimeIndex, start: int = 0, stop: int | None = None) -> dict:
    """Beside the index over days start..stop: yearly return, fall, Sharpe, and the yearly log gap with its t."""
    stop = len(values) if stop is None else stop
    base = (values[start - 1], bench[start - 1]) if start else (1.0, 1.0)
    v, b = values[start:stop] / base[0], bench[start:stop] / base[1]
    span = days[start:stop]
    years = max((span[-1] - span[0]).days / 365.25, 1e-9)
    moves = np.diff(np.log(np.concatenate([[1.0], v]))), np.diff(np.log(np.concatenate([[1.0], b])))
    month = span.year * 12 + span.month
    gap = np.bincount(month - month[0], weights=moves[0] - moves[1])
    excess = np.expm1(moves[0]) - CASH_YIELD_DAILY
    spread = gap.std(ddof=1) if len(gap) > 2 else np.nan
    return {"cagr": 100 * (v[-1] ** (1 / years) - 1), "index_cagr": 100 * (b[-1] ** (1 / years) - 1),
            "mdd": 100 * float((v / np.maximum.accumulate(np.concatenate([[1.0], v]))[1:] - 1).min()),
            "index_mdd": 100 * float((b / np.maximum.accumulate(np.concatenate([[1.0], b]))[1:] - 1).min()),
            "sharpe": float(excess.mean() / max(excess.std(), 1e-12) * np.sqrt(252)),
            "gap": 1200 * float(gap.mean()), "error": 1200 * 1.97 * float(spread) / np.sqrt(len(gap)),
            "t": float(gap.mean() / spread * np.sqrt(len(gap))) if spread > 1e-12 else 0.0}


@functools.cache
def _list_moves(universe: str) -> np.ndarray:
    """Daily return of the whole list in equal weights, each day's members known the day before. No costs."""
    p = panels.load(universe)
    close = np.asarray(p.trade_close)
    with np.errstate(all="ignore"):
        moves = close[1:] / close[:-1] - 1
    moves = np.where(np.asarray(p.member)[:-1] & np.isfinite(moves), moves, np.nan)
    return np.concatenate([[0.0], np.nan_to_num(np.nanmean(moves, axis=1))])


def split(universe: str, out: dict, start: int = 0, stop: int | None = None) -> dict:
    """Where the gap to the index came from, in log points a year: the same exposure day by day, first in the index, then in
    the whole list in equal weights, then in the shares really held. Costs fall on `pick`."""
    p = panels.load(universe)
    bench = np.asarray(p.bench)
    index = (bench[1:] / bench[:-1] - 1)[p.first - 1:]
    whole, idle = _list_moves(universe)[p.first:], np.asarray(p.parked[out["parked"]])[p.first:]
    before = np.concatenate([[0.0], out["exposure"][:-1]])
    own = np.diff(np.log(np.concatenate([[1.0], out["values"]])))
    in_index, in_list = np.log1p(before * index + (1 - before) * idle), np.log1p(before * whole + (1 - before) * idle)
    cut = slice(start, stop)
    pick = own[cut] - in_list[cut]
    month = p.days[p.first:][cut].year * 12 + p.days[p.first:][cut].month
    monthly = np.bincount(month - month[0], weights=pick)
    years = len(pick) / 252
    return {"timing": 100 * float((in_index - np.log1p(index))[cut].sum()) / years, "list": 100 * float((in_list - in_index)[cut].sum()) / years,
            "pick": 100 * float(pick.sum()) / years, "pick_t": float(monthly.mean() / max(monthly.std(ddof=1), 1e-12) * np.sqrt(len(monthly)))}


def signal(plan: Plan) -> dict:
    """The score alone, on month ends: rank correlation with the next month's return, and the return of each fifth."""
    p, f = panels.load(plan.universe), _formulas(plan.universe)
    score = np.where(p.member, np.broadcast_to(f(plan.score), p.member.shape), np.nan)
    at = np.flatnonzero(_ends(plan.universe, "monthly"))
    at = at[at >= p.first - 1]
    close, opened = np.asarray(p.trade_close), np.asarray(p.trade_open)
    ics, fifths = [], []
    for now, then in zip(at[:-1], at[1:]):
        buy = np.where(opened[now + 1] > 0, opened[now + 1], np.nan)
        moved = close[then] / buy - 1
        good = np.isfinite(score[now]) & np.isfinite(moved)
        if good.sum() < 25:
            continue
        s, r = pd.Series(score[now, good]), pd.Series(moved[good])
        ics.append(s.rank().corr(r.rank()))
        fifths.append(r.groupby(np.minimum((s.rank(pct=True, method="first") * 5).astype(int), 4)).mean().to_numpy())
    if len(ics) < 12:
        return {"months": len(ics), "ic": None, "t": None, "fifths": None}
    ics = np.array(ics)
    ics = ics[np.isfinite(ics)]
    return {"months": len(ics), "ic": float(ics.mean()), "t": float(ics.mean() / ics.std(ddof=1) * np.sqrt(len(ics))),
            "fifths": [float(100 * (np.exp(12 * np.log1p(np.array(fifths)[:, k]).mean()) - 1)) for k in range(5)]}


# ── Search ───────────────────────────────────────────────────────────────────

class Search:
    def __init__(self, spec: Spec, workers: int | None = None):
        self.spec = spec
        self.workers = workers or max(1, (os.cpu_count() or 2) - 4)
        self.tried: dict[tuple[int, ...], dict] = {}
        self.sampled: list[tuple[int, ...]] = []  # drawn evenly: the fair sample the parts are compared on

    def _one(self, at: tuple[int, ...]) -> dict:
        plan = self.spec.plan(at)
        out = run(plan)
        days, bench = _bench(plan.universe)
        cut, limits = int(len(days) * SEEN), self.spec.limits
        return {"values": out["values"], "count": out["count"], "invested": out["invested"], "turnover": out["turnover"],
                "valid": out["invested"] >= limits["invested"] and out["count"] >= limits["names"],
                **{name: {**measure(out["values"], bench, days, *span), **split(plan.universe, out, *span)} for name, span in (("seen", (0, cut)), ("later", (cut, None)), ("all", (0, None)))}}

    def evaluate(self, settings: list[tuple[int, ...]]) -> None:
        fresh = [at for at in dict.fromkeys(settings) if at not in self.tried]
        if not fresh:
            return
        with ThreadPoolExecutor(self.workers) as pool:
            self.tried.update(zip(fresh, pool.map(self._one, fresh)))

    def score(self, at: tuple[int, ...]) -> float:
        """The yearly gap to the index per unit of its own noise, on the days the search may see."""
        found = self.tried[at]
        return found["seen"]["pick_t" if self.spec.doc.get("aim") == "pick" else "t"] if found["valid"] else WORST

    def neighbours(self, at: tuple[int, ...]) -> list[tuple[int, ...]]:
        """One step on one axis; a switch, or words that have no order, may take any other value."""
        out = []
        for axis, values in enumerate(self.spec.axes.values()):
            ordered = all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in values)
            steps = [at[axis] - 1, at[axis] + 1] if ordered else [i for i in range(len(values)) if i != at[axis]]
            out += [(*at[:axis], i, *at[axis + 1:]) for i in steps if 0 <= i < len(values)]
        return [n for n in out if self.spec.allowed(n)]

    def explore(self) -> None:
        self.evaluate([self.spec.base()])
        if self.spec.size <= FULL:
            self.sampled = self.spec.grid()
            self.evaluate(self.sampled)
            return
        rng = np.random.default_rng(SEED)
        sizes = [len(v) for v in self.spec.axes.values()]
        while sum(self.tried[at]["valid"] for at in self.sampled) < RANDOM and len(self.sampled) < 5 * RANDOM:
            more = [self._draw(rng, sizes) for _ in range(RANDOM // 2)]
            self.sampled = list(dict.fromkeys(self.sampled + more))
            self.evaluate(self.sampled)
        self._propose(sizes)

    def _draw(self, rng: np.random.Generator, sizes: list[int]) -> tuple[int, ...]:
        """Every value of an axis equally likely, but for the filters: first how many are on, then which."""
        at = [int(rng.integers(n)) for n in sizes]
        filters = [k for k, (path, values) in enumerate(self.spec.axes.items()) if path.startswith("filters.") and False in values]
        if filters:
            on = rng.permutation(filters)[: int(rng.integers(min(len(filters), self.spec.limits["filters"]) + 1))]
            for k in filters:
                values = list(self.spec.axes.values())[k]
                off = values.index(False)
                at[k] = off if k not in on else int(rng.choice([i for i in range(len(values)) if i != off]))
        return tuple(at) if self.spec.allowed(tuple(at)) else self._draw(rng, sizes)

    def _propose(self, sizes: list[int]) -> None:
        import optuna
        optuna.logging.set_verbosity(optuna.logging.ERROR)
        names = list(self.spec.axes)
        space = {n: optuna.distributions.CategoricalDistribution(list(range(k))) for n, k in zip(names, sizes)}
        study = optuna.create_study(direction="maximize", sampler=optuna.samplers.TPESampler(seed=SEED, multivariate=True, constant_liar=True, n_startup_trials=0))
        study.add_trials([optuna.trial.create_trial(params=dict(zip(names, at)), distributions=space, value=self.score(at)) for at in self.sampled])
        for _ in range(RANDOM // BATCH):
            asked = [study.ask(space) for _ in range(BATCH)]
            settings = [tuple(t.params[n] for n in names) for t in asked]
            self.evaluate([at for at in settings if self.spec.allowed(at)])
            for t, at in zip(asked, settings):
                study.tell(t, self.score(at) if at in self.tried else WORST)

    def choose(self) -> tuple[int, ...]:
        """The middle of the best region, not the best point."""
        best = sorted(self.tried, key=self.score, reverse=True)[:SHORTLIST]
        for at in best:
            self.evaluate(self.neighbours(at))
        return max(best, key=lambda at: np.mean([self.score(at), *(self.score(n) for n in self.neighbours(at))]))

    def parts(self) -> list[dict]:
        """What each value of each axis is worth, everything else drawn evenly: median yearly gap, seen and later."""
        out = []
        for axis, (path, values) in enumerate(self.spec.axes.items()):
            for i, value in enumerate(values):
                rows = [self.tried[at] for at in self.sampled if at[axis] == i and self.tried[at]["valid"]]
                if len(rows) >= 10:
                    middle = {w: {k: float(np.median([r[w][k] for r in rows])) for k in ("gap", "pick")} for w in ("seen", "later")}
                    out.append({"part": path, "value": value, "n": len(rows), "seen": middle["seen"]["gap"], "later": middle["later"]["gap"], "seen_pick": middle["seen"]["pick"],
                                "later_pick": middle["later"]["pick"], "mdd": float(np.median([r["all"]["mdd"] for r in rows])), "beat": float(100 * np.mean([r["all"]["gap"] > 0 for r in rows]))})
        return out

    def walk(self, years_first: int = 3) -> dict:
        """Each year holds the setting with the best record on the years before it, among all that were tried."""
        days, bench = _bench(self.spec.doc["universe"])
        keys = [at for at, r in self.tried.items() if r["valid"]] or list(self.tried)
        moves = np.array([np.diff(np.log(np.concatenate([[1.0], self.tried[k]["values"]]))) for k in keys])
        base = np.diff(np.log(np.concatenate([[1.0], bench])))
        gaps = moves - base
        parts, picked = [], []
        for year in sorted(set(days.year))[years_first:]:
            past = days.year < year
            seen = gaps[:, past]
            best = int(np.argmax(seen.mean(axis=1) / np.maximum(seen.std(axis=1), 1e-12)))
            picked.append(self.spec.say(keys[best]))
            parts.append(gaps[best, days.year == year])
        gap = np.concatenate(parts)
        return {"since": int(sorted(set(days.year))[years_first]), "gap": float(100 * gap.sum() / (len(gap) / 252)), "choices": len({text(p) for p in picked}), "last": picked[-1]}


def judge(found: dict) -> dict:
    values = {"signal": found["signal"]["t"], "later": found["choice"]["later"]["gap"], "neighbours": found["neighbours"]["beat"],
              "walk": found["walk"]["gap"], "sure": found["choice"]["all"]["t"]}
    return {name: {"value": None if v is None else round(float(v), 2), "need": GATES[name], "passed": v is not None and bool(v > GATES[name] if name != "neighbours" else v >= GATES[name])}
            for name, v in values.items()}


def study(spec: Spec, workers: int | None = None) -> dict:
    began = dt.datetime.now()
    s = Search(spec, workers)
    s.explore()
    at = s.choose() if spec.axes and not spec.doc.get("made") else spec.base()  # a rule already made is taken as written
    s.evaluate(s.neighbours(at))
    near = [s.tried[n] for n in s.neighbours(at)]
    drop = ("values",)
    days, bench = _bench(spec.doc["universe"])
    found = {
        "key": spec.key, "digest": spec.digest, "name": spec.doc["name"], "source": spec.doc["source"], "idea": spec.doc.get("idea", ""), "universe": spec.doc["universe"],
        "start": str(days[0].date()), "cut": str(days[int(len(days) * SEEN)].date()), "end": str(days[-1].date()),
        "space": spec.size, "tried": len(s.tried), "seconds": 0.0,
        "signal": signal(spec.plan(at)),
        "base": {"setting": spec.say(spec.base()), **{k: v for k, v in s.tried[spec.base()].items() if k not in drop}},
        "choice": {"setting": spec.say(at), **{k: v for k, v in s.tried[at].items() if k not in drop}},
        "neighbours": {"n": len(near), "beat": float(100 * np.mean([n["later"]["gap"] > 0 for n in near])) if near else None},
        "valid": sum(r["valid"] for r in s.tried.values()),
        "beat": float(100 * np.mean([s.tried[a]["all"]["gap"] > 0 for a in (s.sampled or [at]) if s.tried[a]["valid"]] or [0])),
        "parts": s.parts(), "walk": s.walk() if spec.axes else {"since": None, "gap": None, "choices": 1, "last": {}},
        "curve": _curve(s.tried[at]["values"], bench, days),
    }
    found["made"] = spec.doc.get("made")
    found["gates"] = judge(found)
    if found["made"]:  # made from these results: they are no test of it
        found["gates"] = {name: {**gate, "value": None, "passed": False} for name, gate in found["gates"].items()}
    found["seconds"] = round((dt.datetime.now() - began).total_seconds(), 1)
    _record(spec, s)
    return found


def _curve(values: np.ndarray, bench: np.ndarray, days: pd.DatetimeIndex) -> dict:
    monthly = pd.DataFrame({"rule": values, "index": bench}, index=days).resample("ME").last()
    return {"dates": [str(min(d, days[-1]).date()) for d in monthly.index], **{k: [round(float(v), 4) for v in monthly[k]] for k in monthly}}


# ── Ledger ───────────────────────────────────────────────────────────────────

def _record(spec: Spec, s: Search) -> None:
    """Add what was tried. The same setting is kept once for each data and engine it ran on, and counted once in all."""
    import polars as pl
    body = text({k: v for k, v in spec.doc.items() if k != "search"})
    rows = pl.DataFrame([{
        "id": hashlib.sha256((body + text(spec.say(at))).encode()).hexdigest()[:16], "strategy": spec.key, "universe": spec.doc["universe"], "setting": text(spec.say(at)),
        "panel": panels.load(spec.doc["universe"]).id, "engine": VERSION, "at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), **{f"{w}_{k}": float(r[w][k]) for w in ("seen", "later", "all") for k in ("cagr", "mdd", "sharpe", "gap", "t")},
        "pick": r["all"]["pick"], "pick_t": r["all"]["pick_t"], "turnover": r["turnover"], "invested": r["invested"], "valid": bool(r["valid"])} for at, r in s.tried.items()])
    if LEDGER.exists():
        rows = pl.concat([pl.read_parquet(LEDGER), rows], how="diagonal").unique(["id", "panel", "engine"], keep="first", maintain_order=True)
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    rows.write_parquet(LEDGER.with_suffix(".tmp"), compression="zstd")
    os.replace(LEDGER.with_suffix(".tmp"), LEDGER)


def total_tried() -> int:
    import polars as pl
    return pl.scan_parquet(LEDGER).select(pl.col("id").n_unique()).collect().item() if LEDGER.exists() else 0
