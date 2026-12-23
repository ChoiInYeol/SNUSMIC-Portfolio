"""One strategy that grows by one choice at a time, chosen by computation alone. strategies/growth/KEY.toml is the whole input:

    base = "report-signals"                  # its sweep gives the first strategy, its axes the crowd below
    rounds = 6                               # at most this many choices join in one run
    [[goal]]                                 # what the strategy is to reach
    metric = "gap"                           # any number of study.measure
    window = "later"                         # seen, later, old, or live (the days after the last choice joined)
    op = ">="
    value = 5.0
    [[peer]]                                 # another strategy file shown beside it, never part of the search
    key = "report-rs"
    old = { "filters.strong" = false }       # what must be left out in the older years, where a field is missing
    [[idea]]                                 # one entry of the strategy file and the values to try there
    path = "exit.stop"
    values = [0.15, 0.2, 0.25]
    label = "손절"                            # for people; nothing is computed from it
    evidence = [{ file = "report_patterns", path = "eras.new.groups.tech.after", op = ">", than = "eras.new.groups.tech.after_index" }]

Every round tries every idea on the present strategy, and every other choice on the axes of `base`, taken back or changed. The
surest of those that pass joins, and the next round starts from there. It ends when nothing passes. An idea is not
tried on one strategy but on CROWD settings around it: each axis keeps the strategy's value half of the time and is drawn evenly
otherwise. Each is run with and without the change on both lists of years, and only the difference is read. To pass (written
before the first trial, 2026-12-23):

    every_window    the difference is above 0 on the first months, on the later ones and on the older years
    sure            its t over all months of both lists is at least SURE; 3 and not 2, because each round tries many
    every_value     every value tried helps, not only the one that joins (the middle one)
    no_deeper_fall  the crowd's average deepest fall gets no worse than FALL points

The windows choose the strategy, so they cannot prove it as well. Its record begins on the day the last choice joined.
Trials are named by what they are (strategy, idea, data, method) and kept for good, so none is computed or counted twice.
"""
from __future__ import annotations

import copy
import datetime as dt
import functools
import hashlib
import json
import operator
import tomllib
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np

from . import panel as panels
from . import spec as specs
from . import sweep
from .engine import VERSION
from .study import SEEN, measure, split
from .study import run as one

FOLDER = specs.FOLDER / "growth"
CROWD, SURE, FALL, SEED = 1000, 3.0, 3.0, 7
OPS = {">": operator.gt, ">=": operator.ge, "<": operator.lt, "<=": operator.le}
WINDOWS = ("seen", "later", "old")


# ── Objects ──────────────────────────────────────────────────────────────────

def name_of(*parts) -> str:
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False, sort_keys=True, default=str).encode()).hexdigest()[:12]


@dataclass(frozen=True)
class Idea:
    path: str
    values: tuple
    label: str = ""
    evidence: tuple = ()

    @classmethod
    def read(cls, given: dict) -> Idea:
        extra = set(given) - {"path", "values", "label", "evidence"}
        if extra or not given.get("path") or not given.get("values"):
            raise specs.SpecError(f"an idea has path and values, and may have label and evidence; got {json.dumps(given, ensure_ascii=False)}")
        return cls(given["path"], tuple(given["values"]), given.get("label", ""), tuple(given.get("evidence", ())))

    @property
    def middle(self):
        return self.values[len(self.values) // 2]


@dataclass(frozen=True)
class Trial:
    """A verdict. `versions` holds the same numbers for each value alone."""
    id: str
    strategy: str
    path: str
    values: list
    was: object
    data: str
    gap: float
    t: float
    seen: float
    later: float
    old: float
    fall: float
    better: float
    tests: dict
    kept: bool
    settings: int
    versions: list = field(default_factory=list)
    engine: int = 1
    panel: str = ""  # the arrays and costs of both lists of years


# ── A strategy and its changes ───────────────────────────────────────────────

def fixed(spec: specs.Spec, change: dict) -> specs.Spec:
    """The file with these entries written in; what is written is searched no more."""
    doc = copy.deepcopy(spec.doc)
    for path, value in change.items():
        specs._set(doc, path, value)
    doc["off"] = [path for path in doc.get("off", []) if path not in change]
    doc["search"] = {k: v for k, v in doc.get("search", {}).items() if k not in change}
    return specs.Spec(spec.key, doc)


def begin(base: str, rule: dict) -> specs.Spec:
    """The strategy a sweep ended at; its axes stay, for the crowd."""
    now = specs.load(base)
    return functools.reduce(lambda s, item: moved(s, *item), rule.items(), now)


def moved(spec: specs.Spec, path: str, value) -> specs.Spec:
    """The strategy with one choice changed, an axis kept as an axis."""
    if path not in spec.axes:
        return fixed(spec, {path: value})
    doc = copy.deepcopy(spec.doc)
    doc["off"] = [p for p in doc.get("off", []) if p != path]
    if value is False and "." in path:
        doc["off"].append(path)
    else:
        specs._set(doc, path, value)
    if name_of(value) not in {name_of(v) for v in doc["search"][path]}:
        doc["search"][path].append(value)
    return specs.Spec(spec.key, doc)


def present(spec: specs.Spec, path: str):
    """What the strategy has there; False where it has nothing."""
    value = None if path in spec.doc.get("off", []) else specs._get(spec.doc, path)
    return False if value is None else value


def identity(spec: specs.Spec) -> str:
    return name_of(asdict(spec.plan()))


def crowd(spec: specs.Spec, size: int = CROWD) -> list[tuple[int, ...]]:
    """The strategy itself first, then settings around it."""
    base, rng = spec.base(), np.random.default_rng(SEED)
    lengths = [len(v) for v in spec.axes.values()]
    out, tries = {base: None}, 0
    while len(out) < size and tries < 50 * size:
        tries += 1
        at = tuple(b if rng.random() < 0.5 else int(rng.integers(n)) for b, n in zip(base, lengths))
        if spec.allowed(at):
            out[at] = None
    return list(out)


# ── Trying ───────────────────────────────────────────────────────────────────

_held: dict[str, tuple] = {}


def _crowd_run(spec: specs.Spec, settings: list, universe: str, keep: bool) -> tuple[np.ndarray, np.ndarray]:
    """Monthly gaps and deepest falls. The side without the change is the same for many ideas, so it is kept."""
    name = name_of(spec.doc, universe)
    if name not in _held:
        found = sweep.run(spec, universe, settings)
        result = sweep._gaps(found), found["held"][:, 0]
        if not keep:
            return result
        if len(_held) >= 8:
            _held.pop(next(iter(_held)))
        _held[name] = result
    return _held[name]


def difference(before: specs.Spec, after: specs.Spec) -> dict:
    """Monthly log difference, averaged over the crowd: the change against its absence, everything else equal."""
    settings, universe = crowd(before), before.doc["universe"]
    gap, fall, better = {}, [], []
    for name, u in (("new", universe), ("old", sweep.OLD[universe])):
        a, b = _crowd_run(before, settings, u, True), _crowd_run(after, settings, u, False)
        gap[name] = (b[0] - a[0]).mean(axis=0)
        better.append((b[0] - a[0]).mean(axis=1) > 0)
        fall.append(float((b[1] - a[1]).mean()))
    cut = int(len(gap["new"]) * SEEN)
    return {**_numbers(gap["new"][:cut], gap["new"][cut:], gap["old"]), "fall": float(np.mean(fall)), "better": 100 * float((better[0] & better[1]).mean()), "settings": 4 * len(settings),
            "months": (gap["new"][:cut], gap["new"][cut:], gap["old"])}


def _numbers(seen: np.ndarray, later: np.ndarray, old: np.ndarray) -> dict:
    whole = np.concatenate([old, seen, later])
    return {"seen": 1200 * float(seen.mean()), "later": 1200 * float(later.mean()), "old": 1200 * float(old.mean()), "gap": 1200 * float(whole.mean()),
            "t": float(whole.mean() / max(whole.std(ddof=1), 1e-12) * np.sqrt(len(whole)))}


def verdict(versions: list[dict]) -> dict:
    mean = {**_numbers(*(np.mean([v["months"][k] for v in versions], axis=0) for k in range(3))), **{k: float(np.mean([v[k] for v in versions])) for k in ("fall", "better")}}
    tests = {"every_window": min(mean[w] for w in WINDOWS) > 0, "sure": mean["t"] >= SURE, "every_value": all(v["gap"] > 0 for v in versions), "no_deeper_fall": mean["fall"] >= -FALL}
    return {**mean, "tests": tests, "kept": all(tests.values())}


def attempt(now: specs.Spec, idea: Idea, known: dict[str, dict]) -> Trial:
    """One idea in, one verdict out. Both sides write the entry, so that both have the same axes left."""
    data = str(panels.load(now.doc["universe"]).days[-1].date())
    panel = "+".join(panels.load(u).id for u in (now.doc["universe"], sweep.OLD[now.doc["universe"]]))
    trial = name_of(asdict(now.plan()), now.axes, idea.path, idea.values, panel, CROWD, SURE, FALL, SEED, VERSION)
    if trial in known:
        return Trial(**known[trial])
    was = present(now, idea.path)
    before = fixed(now, {idea.path: was})
    versions = [difference(before, fixed(now, {idea.path: value})) for value in idea.values if value != was or isinstance(value, bool) != isinstance(was, bool)]
    return Trial(id=trial, strategy=identity(now), path=idea.path, values=list(idea.values), was=was, data=data, **verdict(versions), settings=sum(v["settings"] for v in versions),
                 versions=[{k: v[k] for k in ("gap", "t", *WINDOWS, "fall")} for v in versions], engine=VERSION, panel=panel)


def holds(evidence: tuple, look: Callable[[str], dict]) -> bool:
    """Whether the numbers an idea rests on say what it claims."""
    def at(file: str, path: str) -> float:
        return functools.reduce(lambda node, step: node[int(step)] if isinstance(node, list) else node[step], path.split("."), look(file))
    try:
        return all(OPS[e["op"]](at(e["file"], e["path"]), at(e["file"], e["than"]) if "than" in e else e["value"]) for e in evidence)
    except (KeyError, IndexError, FileNotFoundError):
        return False  # a number that is not there supports nothing


def turns(now: specs.Spec) -> list[Idea]:
    """Every other choice on the axes, so that an early choice can be taken back once others have joined."""
    out = []
    for path, values in now.axes.items():
        here = present(now, path)
        for value in values:
            if name_of(value) != name_of(here) and now.allowed(moved(now, path, value).base()):
                out.append(Idea(path, (value,)))
    return out


def standing(spec: specs.Spec, since: str | None = None) -> dict:
    """The strategy as it is, beside the index in each window."""
    import pandas as pd
    out, universe = {}, spec.doc["universe"]
    for name, u in (("new", universe), ("old", sweep.OLD[universe])):
        p = panels.load(u)
        r = one(sweep._swap(spec.plan(), u))
        days, bench = p.days[p.first:], np.asarray(p.bench)[p.first:] / np.asarray(p.bench)[p.first - 1]
        ends = np.append(np.flatnonzero(days.month[1:] != days.month[:-1]), len(days) - 1)
        edge = int(ends[int(len(ends) * SEEN) - 1]) + 1
        spans = {"seen": (0, edge), "later": (edge, None), "all": (0, None)} if name == "new" else {"old": (0, None)}
        if name == "new" and since and (first := int(days.searchsorted(pd.Timestamp(since), side="right"))) < len(days) - 20:
            spans["live"] = (first, None)
        for w, span in spans.items():
            out[w] = {**measure(r["values"], bench, days, *span), **split(u, r, *span)}
        out[f"{name}_held"] = {k: r[k] for k in ("count", "invested", "turnover")}
        monthly = pd.DataFrame({"rule": r["values"], "index": bench}, index=days).iloc[ends]
        out[f"{name}_curve"] = {"dates": [f"{d:%Y-%m-%d}" for d in monthly.index], **{k: [round(float(v), 4) for v in monthly[k]] for k in monthly}}
    return out


def goals(asked: list[dict], stand: dict) -> list[dict]:
    out = []
    for g in asked:
        value = stand.get(g["window"], {}).get(g["metric"])  # no live record yet: not known, so not reached
        out.append({**g, "now": value, "reached": value is not None and OPS[g["op"]](value, g["value"])})
    return out


def load(key: str) -> dict:
    doc = tomllib.loads((FOLDER / f"{Path(key).stem}.toml").read_text(encoding="utf-8"))
    return {"rounds": 6, "goal": [], "peer": [], **doc, "idea": [Idea.read(i) for i in doc.get("idea", [])]}


def resume(doc: dict, rule: dict, line: list[dict]) -> specs.Spec:
    return functools.reduce(lambda s, e: moved(s, e["path"], e["value"]), (e for e in line if "path" in e), begin(doc["base"], rule))


def _log(rounds: list[dict], new: dict) -> None:
    """A round that only repeats known trials is no new round."""
    if not rounds or rounds[-1]["strategy"] != new["strategy"] or not set(new["tried"]) <= set(rounds[-1]["tried"]):
        rounds.append(new)


def grow(key: str, rule: dict, before: dict | None, known: dict[str, dict], look: Callable[[str], dict], keep: Callable[[Trial], None], say=print) -> dict:
    """Go on from the record in `before` (None: from the sweep's rule) until nothing passes."""
    doc, today = load(key), f"{dt.date.today()}"
    line = (before or {}).get("line") or [{"id": identity(begin(doc["base"], rule)), "since": today}]
    rounds: list[dict] = []
    for r in (before or {}).get("rounds", []):
        _log(rounds, r)
    now = resume(doc, rule, line)
    for _ in range(doc["rounds"]):
        found = []
        for idea in [*(i for i in doc["idea"] if holds(i.evidence, look)), *turns(now)]:
            if len(idea.values) == 1 and name_of(idea.values[0]) == name_of(present(now, idea.path)):
                continue
            trial = attempt(now, idea, known)
            if trial.id not in known:
                known[trial.id] = asdict(trial)
                keep(trial)
            found.append((trial, idea))
            say(f"  {'통과' if trial.kept else '    '} {idea.path:<20} {str(idea.middle)[:46]:<46} {trial.gap:+6.2f} t {trial.t:+5.1f}  앞 {trial.seen:+5.1f} 뒤 {trial.later:+5.1f} 옛 {trial.old:+5.1f} 낙폭 {trial.fall:+5.1f}")
        passed = sorted((f for f in found if f[0].kept), key=lambda f: -f[0].t)
        _log(rounds, {"date": today, "strategy": identity(now), "tried": [t.id for t, _ in found], "passed": len(passed), "joined": passed[0][0].id if passed else None})
        if not passed:
            break
        trial, idea = passed[0]
        now = moved(now, idea.path, idea.middle)
        line.append({"id": identity(now), "parent": trial.strategy, "since": today, "path": idea.path, "value": idea.middle, "was": trial.was, "label": idea.label, "trial": trial.id})
        say(f"채택: {idea.path} = {idea.middle}")
    stands = []
    for k in range(len(line)):  # each version by itself, so that the line shows what every choice was worth
        stands.append(standing(resume(doc, rule, line[: k + 1]), line[k]["since"]))
    peers = []
    for peer in doc["peer"]:
        own = specs.load(peer["key"])
        both = standing(own) if "old" not in peer else {**standing(own), **{k: v for k, v in standing(fixed(own, peer["old"])).items() if k.startswith("old")}}
        peers.append({"key": peer["key"], "name": own.doc["name"], "changed": list(peer.get("old", {})), "standing": both})
    return {"key": key, "crowd": CROWD, "sure": SURE, "data": str(panels.load(now.doc["universe"]).days[-1].date()), "peers": peers, "line": [{**e, "standing": s} for e, s in zip(line, stands)], "rounds": rounds, "goals": goals(doc["goal"], stands[-1]), "plan": asdict(now.plan())}
