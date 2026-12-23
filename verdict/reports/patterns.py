"""What happens to a share in the year after a club's buy report, by broad group.

    uv run python -m verdict.reports.patterns      # after `va factory build`; writes data/gold/market/report_patterns.json

Every buy report with a target and a full year of prices after it is one case: bought at the next open, followed for 252
sessions, in won, with costs. Three ways to leave are compared on the same cases:

    hold     keep it the whole year
    target   sell at the open after the first close at or above the target
    trend    be in the share only while its last close is above its 200-day average

Two eras are kept apart, 2007-2018 and 2019 on. A pattern counts only when both show it.
"""
from __future__ import annotations

import json
import sys

import numpy as np
import pandas as pd

from verdict import lake
from verdict.backtest import costs
from verdict.factory import panel
from verdict.prices.store import replace_atomic
from verdict.reports.sectors import GROUPS

YEAR, HALF = 252, 126
ERAS = {"old": ("REPORTS_OLD", "2007-01-01", "2019-01-01"), "new": ("REPORTS", "2019-01-01", "2100-01-01")}
WAYS = ("hold", "target", "trend")


def cases(universe: str, since: str, until: str) -> pd.DataFrame:
    p = panel.load(universe)
    f = panel_formulas(p)
    close, opened, own = (np.asarray(x) for x in (p.trade_close, p.trade_open, p.fields["close"]))
    above, bench = f.test("close > mean(close, 200)"), np.asarray(p.bench)
    at = {s: j for j, s in enumerate(p.shares)}
    group = {g: np.asarray(p.fields[g])[0] for g in GROUPS}
    reports = panel._reports()
    reports = reports[(reports["day"] >= max(pd.Timestamp(since), p.days[0])) & (reports["day"] < until) & reports["target_price"].notna()]
    out = []
    for share, day, aim in reports.drop_duplicates(["share", "day"], keep="last")[["share", "day", "target_price"]].itertuples(index=False):
        if share not in at:
            continue
        j, i = at[share], int(p.days.searchsorted(day)) + 1  # traded the session after the report
        if i + YEAR > len(p.days):
            continue
        wait = np.flatnonzero(opened[i:i + 21, j] > 0)
        if not len(wait) or not np.isfinite(own[i - 1, j]) or not aim > own[i - 1, j]:
            continue  # suspended, no price, or already past its target
        i += int(wait[0])
        if i + YEAR > len(p.days):
            continue
        paid, days = opened[i, j], slice(i, i + YEAR)
        path = close[days, j] / paid
        goal = aim / own[i - 1, j] * close[i - 1, j] / paid  # the target, on the price paid
        hits = np.flatnonzero(path >= goal)
        row = {"share": share, "day": day, "group": next(g for g in GROUPS if group[g][j]), "goal": 100 * (goal - 1), "near": 100 * (path.max() - 1) / (100 * (goal - 1)) if goal > 1 else np.nan,
               "hit": bool(len(hits)), "days": float(hits[0] + 1) if len(hits) else np.nan, "index": 100 * (bench[i + YEAR - 1] / bench[i - 1] - 1)}
        if len(hits):
            k = i + int(hits[0])
            row["peak"] = 100 * (path.max() / goal - 1)
            if k + HALF < len(p.days):
                row["after"], row["after_index"] = 100 * (close[k + HALF, j] / close[k, j] - 1), 100 * (bench[k + HALF] / bench[k] - 1)
        inside = {"hold": np.ones(YEAR, bool), "target": np.arange(YEAR) <= (hits[0] if len(hits) else YEAR), "trend": above[i - 1:i + YEAR - 1, j]}
        for way in WAYS:
            row[way] = 100 * (_grow(path, opened[days, j] / paid, inside[way]) - 1)
        out.append(row)
    return pd.DataFrame(out)


def _grow(close: np.ndarray, opened: np.ndarray, inside: np.ndarray) -> float:
    """Money after the year. `inside` is known before each open; what is out earns nothing. A day without an open waits."""
    money, quantity = 1.0, 0.0
    for c, o, stay in zip(close, opened, inside):
        if o > 0 and stay and not quantity:
            money, quantity = 0.0, money * (1 - costs.BASE.buy) / o
        elif o > 0 and not stay and quantity:
            money, quantity = quantity * o * (1 - costs.BASE.sell), 0.0
    return money or quantity * close[-1] * (1 - costs.BASE.sell)


def panel_formulas(p: panel.Panel):
    from verdict.factory.expr import Formulas
    return Formulas({k: np.asarray(v) for k, v in p.fields.items()}, np.asarray(p.member))


def summary(c: pd.DataFrame) -> dict:
    hit = c[c["hit"]]
    after = hit.dropna(subset=["after"])
    out = {"reports": len(c), "goal": c["goal"].median(), "hit": 100 * c["hit"].mean(), "near": 100 * (c["near"] >= 0.8).mean(), "days": hit["days"].median(), "peak": hit["peak"].median(),
           "after": after["after"].mean(), "after_median": after["after"].median(), "after_beat": 100 * (after["after"] > after["after_index"]).mean(), "after_index": after["after_index"].mean(), "index": c["index"].mean()}
    for way in WAYS:
        out |= {way: c[way].mean(), f"{way}_median": c[way].median(), f"{way}_beat": 100 * (c[way] > c["index"]).mean()}
    # Reports of one month share their market, so a month is one observation.
    month = c["day"].dt.to_period("M")
    for way in ("target", "trend"):
        gap = (c[way] - c["hold"]).groupby(month).mean()
        out[f"{way}_t"] = gap.mean() / gap.std(ddof=1) * np.sqrt(len(gap))
    return {k: round(float(v), 2) if k != "reports" else int(v) for k, v in out.items()}


def main() -> int:
    found = {}
    for era, (universe, since, until) in ERAS.items():
        c = cases(universe, since, until)
        found[era] = {"start": f"{c['day'].min():%Y-%m-%d}", "end": f"{c['day'].max():%Y-%m-%d}",
                      "groups": {g: summary(c if g == "all" else c[c["group"] == g]) for g in ("all", *GROUPS)}}
        print(f"\n{era} {found[era]['start']}..{found[era]['end']}")
        print(pd.DataFrame(found[era]["groups"]).round(1).to_string())
    replace_atomic(lake.GOLD_REPORT_PATTERNS, lambda fh: json.dump({"names": GROUPS, "eras": found}, fh, ensure_ascii=False, separators=(",", ":"), allow_nan=False))
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
