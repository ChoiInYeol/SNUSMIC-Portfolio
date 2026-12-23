"""Weekly history of industries and shares by relative strength, for the industry pages and the RS line of a share.

Everything here is computed from naver-stock's private daily bars, and only what no price can be read back from is
returned: ranks from 1 to 99, the part of an industry above its 50-day average, and the mean weekly return of five
or more shares (market/naver.py explains the rule). An industry is today's classification with today's members, so its
past is that of the shares that made it into today's list: good for its shape, too high as a return.

The nightly database holds about 300 sessions and a rank needs 252, so a daily run can compute only the last nine
weeks. The published file therefore keeps the past and each run adds the weeks it lacks (`extended`); the first file
came from the long history (`va market --backfill`).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from verdict.backtest.trend import strength
from verdict.market.ranks import percentile
from verdict.market.shares import FEWEST, FUNDS

WEEKS = 156       # industries: three years
SHARE_WEEKS = 52  # single shares: one year
MEDIUM = 50       # sessions of the average an industry's breadth is counted against
GONE = "00"       # a week without a rank in a share's string of two-digit ranks


def week_ends(days: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """The last session of every finished week. A week that ends before Friday is finished once the next one starts."""
    if days.empty:
        return days
    last = pd.Series(days, index=days).groupby(days.to_period("W-FRI")).last()
    return pd.DatetimeIndex(last if last.iloc[-1].weekday() == 4 else last.iloc[:-1])


def weekly(bars: pd.DataFrame, industry: pd.Series) -> dict:
    """The weeks these bars can tell about: industries' median RS, breadth and mean return, and every share's RS.

    `bars` is indexed by (date, ticker) and adjusted for splits; `industry` maps a ticker to its industry.
    """
    if bars.empty:
        return {"dates": [], "market": [], "industries": {}, "shares": {"dates": [], "rs": {}}}
    close = bars["close"].unstack("ticker").drop(columns=list(FUNDS), errors="ignore")
    ranks = percentile(strength(close))
    average = close.rolling(MEDIUM).mean()
    above = (close > average).where(average.notna() & close.notna())
    ends = week_ends(close.index)
    held = close.ffill(limit=5).loc[ends]
    change = 100 * (held / held.shift(1) - 1)
    ends = ends[ranks.loc[ends].notna().any(axis=1)][-WEEKS:]
    groups = industry.reindex(close.columns)
    groups = groups[groups.map(groups.value_counts()) >= FEWEST]

    def by_group(frame: pd.DataFrame, how: str) -> pd.DataFrame:
        return getattr(frame.loc[ends, groups.index].T.groupby(groups), how)().T

    rs, breadth = by_group(ranks, "median"), 100 * by_group(above.astype(float), "mean")
    returns = by_group(change, "mean").where(by_group(change, "count") >= FEWEST)  # an industry of today was smaller once
    recent = ends[-SHARE_WEEKS:]
    digits = ranks.loc[recent].fillna(0).astype(int).map(lambda v: f"{v:02d}")
    return {
        "dates": [f"{d:%Y-%m-%d}" for d in ends],
        "market": _numbers(change.loc[ends].mean(axis=1), 2),
        "industries": {name: {"rs": _numbers(rs[name], 0), "breadth": _numbers(breadth[name], 0), "change": _numbers(returns[name], 2)} for name in rs.columns},
        "shares": {"dates": [f"{d:%Y-%m-%d}" for d in recent], "rs": {t: "".join(digits[t]) for t in digits.columns if (digits[t] != GONE).any()}},
    }


def extended(old: dict | None, new: dict) -> dict:
    """The published history with the weeks it lacks; an industry or share that is new has an empty past."""
    if not old or not new["dates"]:
        return old or new
    fresh = [i for i, day in enumerate(new["dates"]) if day > old["dates"][-1]]

    def grown(before: list | None, after: list | None) -> list:
        before = before if before is not None else [None] * len(old["dates"])
        return (before + [after[i] if after else None for i in fresh])[-WEEKS:]

    names = {**new["industries"], **old["industries"]}
    industries = {}
    for name in names:
        was, now = old["industries"].get(name), new["industries"].get(name)
        if now is None:  # renamed or dissolved: nothing current to show it beside
            continue
        industries[name] = {key: grown(was and was[key], now[key]) for key in ("rs", "breadth", "change")}
    return {"dates": grown(old["dates"], new["dates"]), "market": grown(old["market"], new["market"]), "industries": industries,
            "shares": _shares(old["shares"], new["shares"])}


def _shares(old: dict, new: dict) -> dict:
    fresh = [i for i, day in enumerate(new["dates"]) if day > old["dates"][-1]]
    blank = GONE * len(old["dates"])
    rs = {t: (old["rs"].get(t, blank) + "".join(line[2 * i:2 * i + 2] for i in fresh))[-2 * SHARE_WEEKS:] for t, line in new["rs"].items()}
    return {"dates": (old["dates"] + [new["dates"][i] for i in fresh])[-SHARE_WEEKS:], "rs": rs}


def _numbers(values: pd.Series, digits: int) -> list:
    rounded = values.astype(float).round(digits)
    return [None if not np.isfinite(v) else int(v) if digits == 0 else float(v) for v in rounded]
