# -*- coding: utf-8 -*-
"""Is a rule good because of the one setting chosen, or wherever you stand near it?

Nothing here proves a rule will work. Each function can only fail to find a sign of overfitting:
- `neighbours`  a lucky setting is a spike: one step away in any direction it stops beating the index.
- `pbo`         the share of half/half splits of the history in which the best setting of one half is below the
                median setting of the other (Bailey et al. 2017, CSCV). On a flat plateau all settings are alike
                and this tends to one half, so it is read together with the first.
- `walk_forward` pick each year's setting on the years before it only, then hold it for that year.
- `bootstrap`   how much of the gap to the index a different draw of the same months could have produced.

The thresholds in PASS were written down before the first run.
"""
from __future__ import annotations

from itertools import combinations

import numpy as np
import pandas as pd

from .config import CASH_YIELD_DAILY

PASS = {"neighbours": 80.0,   # at least this % of one-step neighbours beat the index
        "pbo": 50.0,          # below: choosing on the past beat choosing at random
        "walk_forward": 0.0,  # the yearly choice beat the index by more than this
        "bootstrap": 0.0}     # the lower end of the 95% interval is above this
BLOCKS, DRAWS, BOOT_BLOCK, SEED = 16, 2000, 21, 7


def cagr(returns: np.ndarray, years: float) -> np.ndarray:
    """Percent a year; returns are days by settings (or one column)."""
    return 100 * (np.exp(np.log1p(returns).sum(axis=0) / years) - 1)


def years_between(first: pd.Timestamp, last: pd.Timestamp) -> float:
    return (last - first).days / 365.25


def drawdown(returns: np.ndarray) -> np.ndarray:
    """Deepest fall from a high in percent, per setting."""
    value = np.vstack([np.ones((1, returns.shape[1])), np.cumprod(1 + returns.astype(np.float64), axis=0)])
    return 100 * (value / np.maximum.accumulate(value, axis=0) - 1).min(axis=0)


def _sharpe(total: np.ndarray, squares: np.ndarray, n: np.ndarray | float) -> np.ndarray:
    mean = total / n
    return mean / np.sqrt(np.maximum(squares / n - mean**2, 1e-16))


def neighbours(shape: tuple[int, ...], at: tuple[int, ...]) -> list[tuple[int, ...]]:
    """Settings one step away on exactly one axis."""
    out = []
    for axis, size in enumerate(shape):
        for step in (-1, 1):
            if 0 <= at[axis] + step < size:
                out.append((*at[:axis], at[axis] + step, *at[axis + 1:]))
    return out


def smooth(score: np.ndarray) -> np.ndarray:
    """Each setting's mean score with its one-step neighbours: high on a plateau, not on a spike."""
    total, count = score.copy(), np.ones_like(score)
    for axis in range(score.ndim):
        low = [slice(None)] * score.ndim
        high = list(low)
        low[axis], high[axis] = slice(None, -1), slice(1, None)
        low, high = tuple(low), tuple(high)
        total[low] += score[high]
        count[low] += 1
        total[high] += score[low]
        count[high] += 1
    return total / count


def pbo(returns: np.ndarray, index: np.ndarray, blocks: int = BLOCKS) -> dict:
    """Days by settings. `below_median` is the PBO; `below_index`: the chosen setting earned less than the index."""
    edges = np.linspace(0, len(returns), blocks + 1).astype(int)
    excess = returns.astype(np.float64) - CASH_YIELD_DAILY
    logs, index_logs = np.log1p(returns.astype(np.float64)), np.log1p(index)
    pieces = list(zip(edges[:-1], edges[1:], strict=True))
    total = np.array([excess[a:b].sum(axis=0) for a, b in pieces])
    squares = np.array([(excess[a:b] ** 2).sum(axis=0) for a, b in pieces])
    growth = np.array([logs[a:b].sum(axis=0) for a, b in pieces])
    index_growth = np.array([index_logs[a:b].sum() for a, b in pieces])
    n = np.diff(edges).astype(float)
    below_median, below_index, splits = 0, 0, 0
    for half in combinations(range(blocks), blocks // 2):
        seen = np.zeros(blocks, bool)
        seen[list(half)] = True
        best = int(_sharpe(total[seen].sum(axis=0), squares[seen].sum(axis=0), n[seen].sum()).argmax())
        later = _sharpe(total[~seen].sum(axis=0), squares[~seen].sum(axis=0), n[~seen].sum())
        below_median += bool(later[best] <= np.median(later))
        below_index += bool(growth[~seen, best].sum() <= index_growth[~seen].sum())
        splits += 1
    return {"splits": splits, "below_median": 100 * below_median / splits, "below_index": 100 * below_index / splits}


def walk_forward(returns: np.ndarray, days: pd.DatetimeIndex, index: np.ndarray, shape: tuple[int, ...],
                 base: int, seen_years: int = 2) -> dict:
    """From the third calendar year on: each year uses the setting that looked best on all earlier days.

    `peak` takes the highest Sharpe, `plateau` the highest mean Sharpe with its neighbours. Changing the
    setting at a new year is free here, which flatters both a little.
    """
    excess = returns.astype(np.float64) - CASH_YIELD_DAILY
    years = sorted(set(days.year))[seen_years:]
    picked: dict[str, list[int]] = {"peak": [], "plateau": []}
    parts: dict[str, list[np.ndarray]] = {"peak": [], "plateau": []}
    for year in years:
        past = days.year < year
        score = _sharpe(excess[past].sum(axis=0), (excess[past] ** 2).sum(axis=0), past.sum())
        for name, at in (("peak", int(score.argmax())), ("plateau", int(smooth(score.reshape(shape)).argmax()))):
            picked[name].append(at)
            parts[name].append(returns[days.year == year, at])
    held = days.year >= years[0]
    span = years_between(days[held][0], days[-1])
    every = cagr(returns[held], span)
    return {"years": [int(y) for y in years], "picked": picked,
            **{name: float(cagr(np.concatenate(parts[name]), span)) for name in parts},
            "fixed": float(every[base]), "median": float(np.median(every)), "index": float(cagr(index[held], span))}


def bootstrap(returns: np.ndarray, index: np.ndarray, years: float) -> dict:
    """95% interval of the yearly gap to the index in log points x 100, resampling blocks of a month together."""
    gap = np.log1p(returns.astype(np.float64)) - np.log1p(index)
    rng = np.random.default_rng(SEED)
    starts = rng.integers(0, len(gap), (DRAWS, -(-len(gap) // BOOT_BLOCK)))
    at = (starts[:, :, None] + np.arange(BOOT_BLOCK)).reshape(DRAWS, -1)[:, : len(gap)] % len(gap)
    means = 100 * gap[at].sum(axis=1) / years
    low, high = np.percentile(means, [2.5, 97.5])
    return {"gap": float(100 * gap.sum() / years), "low": float(low), "high": float(high)}


def study(returns: np.ndarray, days: pd.DatetimeIndex, index: np.ndarray, shape: tuple[int, ...],
          base: tuple[int, ...]) -> dict:
    """Everything the page shows about one rule. Settings are columns in C order over `shape`.

    `days` starts with the day the first value stands for, so it has one more entry than `returns`.
    """
    years, start, days = years_between(days[0], days[-1]), days[0], days[1:]
    level = cagr(returns, years).reshape(shape)
    fall = drawdown(returns).reshape(shape)
    bench = float(cagr(index, years))
    near = np.array([level[at] for at in neighbours(shape, base)])
    flat = int(np.ravel_multi_index(base, shape))
    maps = []
    for a, b in combinations(range(len(shape)), 2):
        others = tuple(x for x in range(len(shape)) if x not in (a, b))
        here = tuple(slice(None) if x in (a, b) else base[x] for x in range(len(shape)))
        maps.append({"axes": [a, b], "base": level[here].tolist(), "median": np.median(level, axis=others).tolist(),
                     "beat": (100 * (level > bench).mean(axis=others)).tolist(), "mdd": fall[here].tolist()})
    near_stats = {"n": len(near), "beat": float(100 * (near > bench).mean()), "median": float(np.median(near)),
                  "worst": float(near.min())}
    split, forward, boot = pbo(returns, index), walk_forward(returns, days, index, shape, flat), bootstrap(returns[:, flat], index, years)
    return {
        "start": str(start.date()), "end": str(days[-1].date()), "settings": int(level.size),
        "cagr": float(level[base]), "mdd": float(fall[base]), "index_cagr": bench, "best": float(level.max()), "median": float(np.median(level)),
        "best_at": [int(i) for i in np.unravel_index(int(level.argmax()), shape)],
        "rank": float(100 * (level > level[base]).mean()), "beat": float(100 * (level > bench).mean()),
        "neighbours": near_stats, "pbo": split, "walk_forward": forward, "bootstrap": boot, "maps": maps,
        "passed": {"neighbours": near_stats["beat"] >= PASS["neighbours"], "pbo": split["below_median"] < PASS["pbo"],
                   "walk_forward": forward["plateau"] - forward["index"] > PASS["walk_forward"],
                   "bootstrap": boot["low"] > PASS["bootstrap"]},
    }
