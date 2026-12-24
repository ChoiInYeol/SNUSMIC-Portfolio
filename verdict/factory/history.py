"""The followed strategy's daily value since 2020, beside what a reader could have held instead.

The rule is run again each evening on the reports and prices known now, by the engine and at the costs of every backtest.
From the evening its first decisions were published, the line goes on with those (factory/track.py): a report or a price
corrected later must not change what the rule is said to have earned since.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from verdict import lake
from verdict.backtest import costs
from verdict.backtest.config import SIM_START
from verdict.factory import study, track
from verdict.factory.engine import engine
from verdict.factory.expr import Formulas
from verdict.factory.live import Quotes
from verdict.factory.spec import Plan
from verdict.prices.indices import load_kospi, load_kospi_total_return, load_usdkrw

IN_DOLLARS = ("NASDAQ100", "SP500", "US_TOP10")


def backtest(plan: Plan, quotes: Quotes) -> pd.Series:
    """What 1 put in the day before SIM_START was worth each day. Each part of the money decides at its own day after a
    month's last Korean session, as on the published list."""
    days, f = quotes.days, Formulas(quotes.fields, quotes.member)
    ok = quotes.member.copy()
    for test in plan.filters:
        ok &= f.test(test)
    score, up = np.where(ok, np.broadcast_to(f(plan.score), ok.shape), np.nan), f.test(plan.market)[:, 0]
    seoul = np.flatnonzero(days.isin(load_kospi().index))
    month, first = days[seoul].to_period("M"), int(days.searchsorted(pd.Timestamp(SIM_START)))
    ends, funds, zero = np.flatnonzero(month[1:] != month[:-1]), track.parked(days), np.zeros(ok.shape)
    runs = []
    for after in plan.after:
        at = seoul[(ends + after)[ends + after < len(seoul)]]
        decides, last = np.zeros(len(days), bool), np.searchsorted(at, np.arange(len(days)), side="right") - 1
        decides[at] = True
        on = np.where(last >= 0, up[at[np.maximum(last, 0)]], False).astype(float)
        runs.append(engine()(quotes.opened, quotes.won, score, zero.astype(bool), quotes.dead, zero, np.full(ok.shape, np.nan), decides, on, funds, plan.hold, plan.size,
                             max(plan.hold, round(plan.hold * plan.keep)), plan.reweight, plan.refill, 0.0, 0.0, 0, 0, costs.BASE.buy, costs.BASE.sell, costs.BASE.park, first))
    return pd.Series(study.combined(runs, days[first:])[0], index=days[first:])


def line(plan: Plan, quotes: Quotes, lived: dict | None) -> pd.Series:
    """The backtest up to the evening of the first published decisions, then what `lived` (track.follow) says they earned."""
    values = backtest(plan, quotes)
    if lived is None:
        return values
    before = values[:pd.Timestamp(lived["since"])]
    return pd.concat([before, before.iloc[-1] * (1 + pd.Series(lived["rule"], index=pd.to_datetime(lived["dates"])) / 100)])


def rivals(days: pd.DatetimeIndex) -> dict[str, pd.Series]:
    """The KOSPI and the lines of prices/benchmarks.py, distributions reinvested, in won: 1 at the last close before `days`."""
    before = days[0] - pd.Timedelta(days=1)
    known, dollar = pd.read_csv(lake.GOLD_BENCHMARKS, index_col=0, parse_dates=True), load_usdkrw().dropna()

    def on_days(series: pd.Series) -> pd.Series:
        return series.reindex(series.index.union([before, *days])).ffill()
    out = {}
    for name, own in {"KOSPI": load_kospi_total_return(), **{name: known[name].dropna() for name in known}}.items():
        worth = on_days(own) * (on_days(dollar) if name in IN_DOLLARS else 1.0)
        out[name] = worth[days] / worth[before]
        if out[name].isna().any():
            raise RuntimeError(f"{name} has no close on the days it is compared on")
    return out


def evidence(values: pd.Series, index: pd.Series, made: str) -> dict:
    """The line in the numbers the pages show. `made` is the day the rule was: only what came after it is news."""
    m = study.measure(values.to_numpy(), index.to_numpy(), values.index)
    return {"start": f"{values.index[0]:%Y-%m-%d}", **{f"{k}_pct": round(m[k], 1) for k in ("cagr", "mdd", "index_cagr", "index_mdd")},
            "low": round(m["gap"] - m["error"], 1), "high": round(m["gap"] + m["error"], 1), "made": made}


def page(key: str, values: pd.Series, others: dict[str, pd.Series]) -> dict:
    """gold/strategy/nav.json: every line at 100 the day before the first session."""
    def points(series: pd.Series) -> list[float]:
        return [100.0, *(round(100 * float(v), 2) for v in series)]
    return {"dates": [f"{d:%Y-%m-%d}" for d in (values.index[0] - pd.Timedelta(days=1), *values.index)],
            "strategies": {key: points(values)}, "benchmarks": {name: points(series) for name, series in others.items()}}
