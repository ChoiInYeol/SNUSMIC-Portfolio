"""Judging by sliding windows: choose on the years before a year, look at that year, move on by one.

Fixed on 2026-12-25, before any number of it was seen (docs/ALPHA-FACTORY.md). It all rests on one table, the monthly log gap to the
KOSPI with dividends of every setting of a sweep:

    states    how the market stood at the close before each month
    worth     the mean gap of all settings with a value, for every value of every condition, month by month
    choose    one setting from some months: of every condition the value worth most in them, never the best setting
    walk      the setting each way of choosing holds, month by month from the sixth year on, chosen from earlier months alone
    record    what those settings earned: a line of months of which none was seen before it was chosen
    told      a line of months beside another as a reader compares them: by year, by state of the market, and whether it is more than luck

Choosing and the question of luck rest on the log gaps. What a reader sees are plain differences of returns, of the same sign.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from functools import cached_property

import numpy as np
import pandas as pd

from verdict.backtest import costs
from verdict.factory import graph, panel as panels, study, sweep
from verdict.factory.spec import Plan, Spec
from verdict.prices.indices import fetch_yahoo_index, load_kospi, load_kospi_total_return, load_usdkrw

LEARN = {"five": 60, "three": 36, "all": 9999}  # how many months before a year its choice is made from, at most
ALIKE = 12  # months that began in the present state, before `alike` looks at them alone
AVERAGE, LATELY = 200, 63  # sessions
STATES = ("turned_up", "up", "turned_down", "down")
CHANGE = float(np.log1p(-(costs.BASE.sell + costs.BASE.buy)))  # one setting for another: everything is sold and bought anew
SURE = 1.97  # standard errors on either side: 95%
EARLIER = {"REPORTS": ("REPORTS_OLD",)}  # a list whose years before are a list of their own
RALLY = 2025  # from then on two shares carried the KOSPI, so results are told up to the year before as well. A cut made after seeing them: nothing is tested on it
TRIED = 2_642_379  # settings tried before the present sweep, all by 2026-12-25; add a sweep's own when its file changes


@dataclass(frozen=True)
class Table:
    """What every setting of a sweep did, in the order of the file's grid."""
    sizes: tuple[int, ...]  # how many values each condition has
    settings: np.ndarray    # settings by conditions: the place of the value on each
    gaps: np.ndarray        # settings by months
    index: np.ndarray       # the KOSPI's own month, log, with dividends
    days: pd.DatetimeIndex  # the last session of each month

    @cached_property
    def months(self) -> pd.PeriodIndex:
        return self.days.to_period("M")

    @cached_property
    def places(self) -> np.ndarray:
        return np.ravel_multi_index(self.settings.astype(np.int64).T, self.sizes)

    def row(self, setting) -> int | None:
        """Where a setting is; None if the file forbids it."""
        place = np.ravel_multi_index(tuple(setting), self.sizes)
        row = int(np.searchsorted(self.places, place))
        return row if row < len(self.places) and self.places[row] == place else None


# ── The method ───────────────────────────────────────────────────────────────

def states(close: pd.Series, months: pd.PeriodIndex) -> np.ndarray:
    """The place in STATES of each month, by the closes before its first day. The first averages are those of the closes there are."""
    above = close > close.rolling(AVERAGE, min_periods=AVERAGE // 2).mean()
    turned = (above.astype(float).diff() != 0).rolling(LATELY, min_periods=1).max() > 0
    before = close.index.searchsorted(months.start_time) - 1
    if before.min() < 0:
        raise ValueError(f"no close before {months[before < 0][0]}")
    return (np.where(above, 0, 2) + np.where(turned, 0, 1))[before]


def worth(t: Table) -> np.ndarray:
    """The mean gap of all settings with a value, month by month: a row for every value of every condition, one condition after another."""
    total, count = np.zeros((sum(t.sizes), t.gaps.shape[1])), np.zeros(sum(t.sizes))
    for k in range(0, len(t.gaps), sweep.CHUNK):
        rows = t.settings[k:k + sweep.CHUNK] + np.cumsum([0, *t.sizes[:-1]])
        has = np.zeros((len(rows), len(total)))
        np.put_along_axis(has, rows, 1.0, axis=1)
        total += has.T @ t.gaps[k:k + sweep.CHUNK]
        count += has.sum(axis=0)
    return total / count[:, None]


def choose(t: Table, means: np.ndarray, past: slice | np.ndarray) -> int:
    """The setting made of the values that were worth most in the months `past`; where the file forbids it, the one closest to it.

    A sum is largest where each of its parts is, so all settings need a look only when that one is forbidden."""
    parts = np.split(means[:, past].mean(axis=1), np.cumsum(t.sizes)[:-1])
    best = t.row([part.argmax() for part in parts])
    return int(sum(part[column] for part, column in zip(parts, t.settings.T)).argmax()) if best is None else best


def begin(months: pd.PeriodIndex) -> int:
    """The first month that is looked at: a January with the years of `five` before it."""
    return next(k for k in range(LEARN["five"], len(months)) if months[k].month == 1)


def walk(t: Table, means: np.ndarray, state: np.ndarray) -> tuple[int, dict[str, np.ndarray]]:
    """That month, and the row each way of choosing holds from it on."""
    start = begin(t.months)
    held: dict[str, list[int]] = {name: [] for name in (*LEARN, "alike", "top")}
    for k in range(start, len(t.months)):
        if t.months[k].month == 1:
            now = {name: choose(t, means, slice(max(0, k - n), k)) for name, n in LEARN.items()}
            now["top"] = int(t.gaps[:, k - LEARN["five"]:k].sum(axis=1, dtype=np.float64).argmax())
        same = np.flatnonzero(state[:k] == state[k])
        now["alike"] = choose(t, means, same if len(same) >= ALIKE else slice(k))
        for name, rows in held.items():
            rows.append(now[name])
    return start, {name: np.array(rows) for name, rows in held.items()}


def record(t: Table, rows: np.ndarray) -> np.ndarray:
    """The gaps of the settings held in the last months of the table, less what changing them costs."""
    own = t.gaps[rows, np.arange(len(t.months) - len(rows), len(t.months))].astype(np.float64)
    own[1:] += CHANGE * (rows[1:] != rows[:-1])
    return own


def mixed(t: Table) -> np.ndarray:
    """Nothing chosen: the same money in every setting, made equal again each month."""
    return np.log(sum(np.exp(t.gaps[k:k + sweep.CHUNK]).sum(axis=0, dtype=np.float64) for k in range(0, len(t.gaps), sweep.CHUNK)) / len(t.gaps))


def told(own: np.ndarray, base: np.ndarray, months: pd.PeriodIndex, state: np.ndarray) -> dict:
    """Two lines of monthly log returns: the growth a year of the first, and by how many %p it beats the second, over all months, in each
    year (its return, not a pace) and over the months of each state (a pace per year). NaN is a month without a record."""
    there = np.isfinite(own)
    gap = (own - base)[there]

    def pace(line: np.ndarray, when: np.ndarray) -> float:
        return 100 * float(np.expm1(12 * line[when].mean()))

    def lead(when: np.ndarray) -> float | None:
        return pace(own, when) - pace(base, when) if when.any() else None
    years = [100 * float(np.expm1(own[when].sum()) - np.expm1(base[when].sum())) for when in (months.year == year for year in dict.fromkeys(months.year))]
    return {"cagr": pace(own, there), "gap": lead(there), "sure": bool(abs(gap.mean()) > SURE * gap.std(ddof=1) / np.sqrt(len(gap))), "ahead": sum(y > 0 for y in years),
            "years": [y if np.isfinite(y) else None for y in years], "states": [lead(there & (state == s)) for s in range(len(STATES))]}


def fall(line: np.ndarray) -> float:
    """The deepest fall of the month-end values, in %. On daily closes it is deeper."""
    values = np.exp(np.concatenate([[0.0], np.cumsum(line)]))
    return 100 * float((values / np.maximum.accumulate(values) - 1).min())


# ── What it is done with ─────────────────────────────────────────────────────

def moves(level: pd.Series, days: pd.DatetimeIndex) -> np.ndarray:
    """Log return of an index or a fund in each month that ends on these days."""
    return np.diff([np.log(level[:day].iloc[-1]) for day in (days[0] - pd.offsets.MonthEnd(), *days)])


def read(spec: Spec, say=lambda done, of: None) -> Table:
    found = sweep.kept(spec, say)
    days = pd.DatetimeIndex(found["months"])
    index = moves(load_kospi_total_return(), days)
    return Table(tuple(len(values) for values in spec.axes.values()), found["settings"], sweep.monthly_gaps(found["monthly"], index), index, days)


def written(spec: Spec, months: pd.PeriodIndex) -> np.ndarray:
    """The monthly log returns of a file as it stands. NaN in a year it has no whole record of."""
    own, universe = pd.Series(np.nan, index=months), spec.doc["universe"]
    for name in (*EARLIER.get(universe, ()), universe):
        p, found = panels.load(name), study.run(replace(spec.plan(), universe=name))
        if found["count"] > 0:  # never a share: that list lacks something the file asks for
            level = pd.Series(np.log(found["values"]), p.days[p.first:].to_period("M")).groupby(level=0).last()
            own.update(pd.Series(np.diff(level, prepend=0.0), level.index))
    return own.where(own.notna().groupby(months.year).transform("all")).to_numpy()


def alone(spec: Spec) -> dict:
    """One file as it stands beside the KOSPI, over the years that the pages show."""
    p = panels.load("POOL")
    days = p.days[p.first:]
    days = days[sweep.month_ends(days)]
    months = days.to_period("M")
    looked = slice(begin(months), None)
    return {"tested": list(dict.fromkeys(months[looked].year.tolist())),
            **told(written(spec, months)[looked], moves(load_kospi_total_return(), days)[looked], months[looked], states(load_kospi(), months)[looked])}


def without(plan: Plan, t: Table, year: int) -> dict:
    """The months of a year in which a setting held no share on any day, and what the KOSPI returned over just those."""
    p = panels.load(plan.universe)
    most = pd.Series(study.run(plan)["exposure"], p.days[p.first:].to_period("M")).groupby(level=0).max()
    none = (most.reindex(t.months).to_numpy() == 0) & (t.months.year == year)
    return {"months": int(none.sum()), "index": 100 * float(np.expm1(t.index[none].sum()))}


def effects(spec: Spec, means: np.ndarray, t: Table, state: np.ndarray) -> list[dict]:
    """What a value is worth: the typical setting with it against the typical one without, where a condition can be off; against the one
    with the other value, where there are two; against the average of the values, where there are more (`against` is None).
    `most` is the year that did most for the difference, and what is left of it over the other years."""
    def besides(own: np.ndarray, base: np.ndarray) -> dict:
        whole, year = told(own, base, t.months, state), t.months.year
        most = max(zip(whole["years"], dict.fromkeys(year)), key=lambda y: y[0] * np.sign(whole["gap"]))[1]
        rest = year != most
        return {**whole, "most": {"year": int(most), "rest": told(own[rest], base[rest], t.months[rest], state[rest])["gap"]}}
    out, first = [], 0
    for path, values in spec.axes.items():
        own = means[first:first + len(values)]
        first += len(values)
        base = values.index(False) if False in values else 0 if len(values) == 2 else None
        beside = own.mean(axis=0) if base is None else own[base]
        out += [{"part": path, "value": value, "against": None if base is None else values[base], **besides(line + t.index, beside + t.index)}
                for k, (value, line) in enumerate(zip(values, own)) if k != base]
    return out


def judge(spec: Spec, followed: Spec, files: list[Spec], say=lambda done, of: None) -> dict:
    """Everything the two factory pages show, but for names."""
    t = read(spec, say)
    months, state, means = t.months, states(load_kospi(), t.months), worth(t)
    start, held = walk(t, means, state)
    index, still, tested = t.index[start:], np.zeros(len(months)), (months[start:], state[start:])
    lines = {name: record(t, rows) + index for name, rows in held.items()}
    abroad = moves(fetch_yahoo_index("SPY", "SPY"), t.days) + moves(load_usdkrw().dropna(), t.days)  # with dividends, in won
    own = {f.key: written(f, months)[start:] for f in files}
    lines |= {"rule": written(followed, months)[start:], "mix": mixed(t)[start:] + index, "KOSPI": index, "SP500": abroad[start:]}
    of_year = {int(month.year): int(row) for month, row in zip(tested[0], held["five"]) if month.month == 1}
    like, gap = t.row(graph.nearest(spec, followed)), t.gaps.mean(axis=1, dtype=np.float64)

    def early(line: np.ndarray, base: np.ndarray, months: pd.PeriodIndex, state: np.ndarray) -> dict:
        before = months.year < RALLY
        return told(line[before], base[before], months[before], state[before])

    def dot(row: int) -> dict:
        picked, line = [year for year, chosen in of_year.items() if chosen == row], (t.gaps[row] + t.index, t.index, months, state)
        return {"kind": "rule" if row == like else "picked" if picked else "setting", "picked": picked, "at": t.settings[row].tolist(), **told(*line), "until": early(*line)["states"]}
    chosen = early(lines["five"], index, *tested)
    return {
        "as_of": f"{t.days[-1]:%Y-%m-%d}", "tried": TRIED + len(t.settings), "sweep": spec.key, "rule": followed.key, "settings": len(t.settings), "learn_years": LEARN["five"] // 12,
        "years": list(dict.fromkeys(months.year.tolist())), "tested": list(of_year),
        "months": {name: dict(zip(STATES, np.bincount(own, minlength=len(STATES)).tolist())) for name, own in (("years", state), ("tested", tested[1]))},
        "index": {"years": told(t.index, still, months, state), "tested": told(index, still[start:], *tested)},  # the KOSPI's own returns
        "methods": [{"key": name, "mdd": fall(line), **told(line, index, *tested)} for name, line in lines.items()],
        "choice": told(lines["five"], lines["mix"], *tested),  # choosing against not choosing
        "until": {"year": RALLY - 1, "cagr": chosen["cagr"], "gap": chosen["gap"],
                  "files": [{"ahead": sum(gap > 0 for gap in gaps if gap is not None), "of": sum(gap is not None for gap in gaps)}
                            for gaps in zip(*(early(line, index, *tested)["states"] for line in own.values()))]},
        "curves": {"dates": [f"{day:%Y-%m-%d}" for day in t.days[start - 1:]],
                   "lines": {name: (100 * np.exp(np.cumsum([0.0, *lines[name]]))).tolist() for name in ("five", "rule", "KOSPI", "SP500")}},
        "picks": [{"year": year, "at": t.settings[row].tolist(), "gap": gap, "out": without(spec.plan(tuple(t.settings[row])), t, year)}
                  for (year, row), gap in zip(of_year.items(), told(lines["five"], index, *tested)["years"])],
        "strategies": [{"key": key, **told(line, index, *tested)} for key, line in own.items()],
        "axes": [{"part": path, "values": values, "signal": "." not in path and values == [0, 1]} for path, values in spec.axes.items()],
        "combos": [dot(row) for row in graph.draw(spec, t.places, gap, [like, *of_year.values()])],
        "all": {"beat": 100 * float((gap > 0).mean()), **told(t.gaps.mean(axis=0, dtype=np.float64) + t.index, t.index, months, state)},  # the map shows good ones only
        "effects": effects(spec, means, t, state),
    }
