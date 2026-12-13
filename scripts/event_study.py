"""What happened after each buy report: excess return over its market, day by day for a year.

Day 0 is the first close after the publication date, the first price a reader could act on. The excess
return on day t is buy-and-hold: (stock_t / stock_0) / (index_t / index_0) - 1, against the report's own
benchmark (KOSPI, KOSDAQ or the S&P 500, as report scoring uses). A stock that stops trading keeps its last
close. Korean prices exclude dividends, as do the price indices; US prices include them, so US excess
returns lean slightly high.

Confidence intervals resample tickers, not reports (2,000 draws, fixed seed): several reports on one stock
move together and must not count as independent evidence.

This is an after-the-fact description of the archive, not a signal: it uses prices after each as_of date,
so nothing here feeds a strategy.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.special import stdtr  # scipy.stats alone took 0.7s to import

HORIZON = 250          # trading days, about a year
STEP = 5               # sampled every week: 51 points is plenty for a chart
DRAWS = 2000
SEED = 7
EDGES = list(range(-100, 201, 20))  # one-year excess return histogram, %p; the last bin is open-ended


def spearman(x: np.ndarray, y: np.ndarray) -> tuple[float, float]:
    """scipy.stats.spearmanr: Pearson correlation of average ranks, two-sided p from Student's t (n-2)."""
    rx, ry = pd.Series(x).rank().to_numpy(), pd.Series(y).rank().to_numpy()
    r = float(np.corrcoef(rx, ry)[0, 1])
    n = len(rx)
    with np.errstate(divide="ignore"):
        t = r * np.sqrt((n - 2) / ((1.0 - r) * (1.0 + r)))
    return r, float(2 * stdtr(n - 2, -abs(t)))


def skew(y: np.ndarray) -> float:
    """scipy.stats.skew (biased): third central moment over the second to the 1.5."""
    d = y - y.mean()
    return float((d ** 3).mean() / (d ** 2).mean() ** 1.5)


def excess_path(stock: pd.Series, index: pd.Series, published: pd.Timestamp, horizon: int = HORIZON) -> np.ndarray | None:
    """Buy-and-hold excess return (%) for days 0..horizon; NaN beyond the data. None when unpriced."""
    after = stock.index[stock.index > published]
    if len(after) == 0:
        return None
    window = stock.loc[after[0]:].iloc[: horizon + 1]
    bench = index.reindex(window.index).ffill()
    if pd.isna(bench.iloc[0]):
        return None
    path = np.full(horizon + 1, np.nan)
    path[: len(window)] = ((window.values / window.iloc[0]) / (bench.values / bench.iloc[0]) - 1) * 100
    if len(window) < horizon + 1 and window.index[-1] < index.index[-1]:
        # Stopped trading before the horizon (delisted or merged): hold the last close against the index.
        rest = index.loc[window.index[-1]:].iloc[1: horizon + 1 - len(window) + 1]
        held = (window.iloc[-1] / window.iloc[0]) / (rest.values / bench.iloc[0]) - 1
        path[len(window): len(window) + len(rest)] = held * 100
    return path


def _bootstrap_band(paths: np.ndarray, clusters: np.ndarray, days: list[int]) -> tuple[list, list]:
    rng = np.random.default_rng(SEED)
    keys, inverse = np.unique(clusters, return_inverse=True)
    sub = paths[:, days]
    sums = np.zeros((len(keys), len(days)))
    counts = np.zeros((len(keys), len(days)))
    np.add.at(sums, inverse, np.nan_to_num(sub))
    np.add.at(counts, inverse, ~np.isnan(sub))
    draws = rng.integers(0, len(keys), size=(DRAWS, len(keys)))
    weights = np.zeros((DRAWS, len(keys)))
    np.add.at(weights, (np.repeat(np.arange(DRAWS), len(keys)), draws.ravel()), 1)
    with np.errstate(invalid="ignore", divide="ignore"):
        means = (weights @ sums) / (weights @ counts)
    lo, hi = np.nanpercentile(means, [2.5, 97.5], axis=0)
    return [round(float(v), 2) for v in lo], [round(float(v), 2) for v in hi]


def _series(paths: np.ndarray, clusters: np.ndarray, days: list[int]) -> dict:
    sub = paths[:, days]
    lo, hi = _bootstrap_band(paths, clusters, days)
    return {
        "n": [int(v) for v in np.sum(~np.isnan(sub), axis=0)],
        "mean": [round(float(v), 2) for v in np.nanmean(sub, axis=0)],
        "median": [round(float(v), 2) for v in np.nanmedian(sub, axis=0)],
        "lo": lo,
        "hi": hi,
    }


def summarize(paths: np.ndarray, tickers: list[str], upside: list[float | None]) -> dict:
    """The page model: paths for all reports and by stated-upside third, plus one-year headline numbers."""
    clusters = np.array(tickers)
    days = list(range(0, HORIZON + 1, STEP))
    up = np.array([np.nan if u is None else float(u) for u in upside])
    has_up = ~np.isnan(up)
    cuts = np.nanquantile(up, [1 / 3, 2 / 3])
    groups = [{"key": "all", "label": "전체", **_series(paths, clusters, days)}]
    thirds = [("low", "상승여력 하위 ⅓", up <= cuts[0]), ("mid", "중위 ⅓", (up > cuts[0]) & (up <= cuts[1])),
              ("high", "상위 ⅓", up > cuts[1])]
    for key, label, mask in thirds:
        mask = mask & has_up
        groups.append({"key": key, "label": label, "range": [round(float(np.nanmin(up[mask])), 1),
                       round(float(np.nanmax(up[mask])), 1)], **_series(paths[mask], clusters[mask], days)})

    year = paths[:, HORIZON]
    done = ~np.isnan(year)
    y = year[done]
    rho, p = spearman(up[done & has_up], year[done & has_up])
    counts, _ = np.histogram(np.clip(y, EDGES[0], EDGES[-1] - 1e-9), bins=EDGES)
    over = int((y >= EDGES[-1]).sum())
    counts[-1] -= over  # the last regular bin keeps only values below the open-ended edge
    week = paths[:, STEP]
    return {
        "horizon": HORIZON,
        "days": days,
        "groups": groups,
        "year": {
            "n": int(done.sum()),
            "mean": round(float(y.mean()), 2),
            "median": round(float(np.median(y)), 2),
            "beat_pct": round(float((y > 0).mean() * 100), 1),
            "lo": groups[0]["lo"][-1],
            "hi": groups[0]["hi"][-1],
            "skew": round(skew(y), 2),
            # Drop the best tenth of reports and the average flips: the mean rests on a few large winners.
            "mean_without_top_decile": round(float(np.sort(y)[: len(y) - max(1, len(y) // 10)].mean()), 2),
        },
        "week": {"mean": groups[0]["mean"][1], "lo": groups[0]["lo"][1], "hi": groups[0]["hi"][1],
                 "n": int((~np.isnan(week)).sum())},
        "upside_rank": {"rho": round(rho, 3), "p": round(p, 3),
                        "n": int((done & has_up).sum())},
        "histogram": {"edges": EDGES, "counts": [int(c) for c in counts] + [over]},
    }
