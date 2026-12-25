"""The followed strategy's daily value since 2020, beside what a reader could have held instead.

Until the rule was published the line is a backtest, run once on every share that was in the pool at the time and kept in
data/gold/strategy/backtest.json: that takes private prices, and running it again would change what had been shown. From
there the line goes on with what was decided and published (factory/track.py). A session once shown keeps its value, but
for the last one, on which New York had not closed yet.

    uv run python -m verdict.factory.history    # once, before the first evening of a new rule
"""
from __future__ import annotations

import datetime as dt
import json
import sys

import pandas as pd

from verdict import lake
from verdict.backtest.config import SIM_START
from verdict.factory import live, panel, spec, study, track
from verdict.files import replace_atomic
from verdict.portfolio.idea_record import LIST, logs
from verdict.prices.calendars import month_ended
from verdict.prices.indices import load_kospi_total_return, load_usdkrw

IN_DOLLARS = ("NASDAQ100", "SP500", "US_TOP10")
MONTHS = 24  # of decisions, to know what is held at the end: a share stays while it is strong, but not for two years on nothing


def backtest(found: spec.Spec) -> dict:
    """The line on the panel, at 100 the day before SIM_START, and what each part of the money holds at its end."""
    plan, p = found.plan(), panel.load(found.doc["universe"])
    values = pd.Series(study.run(plan)["values"], index=p.days[p.first:])
    own = 100 * values[pd.Timestamp(SIM_START):] / values[:pd.Timestamp(SIM_START) - pd.Timedelta(days=1)].iloc[-1]
    return {"made": found.doc["made"], "panel": p.id, "parts": standing(plan, p), "dates": [_before(own), *(f"{d:%Y-%m-%d}" for d in own.index)],
            "values": [100.0, *(round(float(v), 2) for v in own)]}


def standing(plan: spec.Plan, p: panel.Panel) -> list[dict]:
    """The decision of each part of the money that stands at the panel's end, worked out month by month."""
    rows, out = slice(-(MONTHS * 21 + 2 * 252), None), []
    quotes = live.Quotes(p.days[rows], p.shares, {k: p.fields[k][rows] for k in ("close", "high", "report_age", "in_index", "home")}, p.member[rows],
                         p.trade_open[rows], p.trade_close[rows], p.dead[rows], panel.sessions(p.days[rows], p.shares))
    for after in plan.after:
        days, held = [month_ended(p.days[-1].date(), after)], ()
        while len(days) < MONTHS:
            days.append(month_ended(days[-1] - dt.timedelta(days=1), after))
        for day in reversed(days):
            held = live.decide(plan, quotes.until(day), set(held)).shares
        out.append({"after": after, "day": days[0].isoformat(), "shares": list(held)})
    return out


def past() -> dict:
    return json.loads(lake.GOLD_BACKTEST.read_text(encoding="utf-8"))


def line(plan: spec.Plan, past: dict, records: list[dict], quotes: live.Quotes) -> pd.Series:
    """The backtest to its end, then what followed. The sessions shown before stay as they were."""
    nav, frozen = json.loads(lake.GOLD_NAV.read_text(encoding="utf-8")), pd.Series(past["values"], index=pd.to_datetime(past["dates"]))
    shown = pd.Series(nav["strategies"].get(LIST), index=pd.to_datetime(nav["dates"]))
    kept = shown[shown.index < min(shown.index[-1], quotes.days[-1])]
    if len(kept) < len(frozen) or not kept.iloc[:len(frozen)].equals(frozen):  # the line of another rule, or of this one's first evening
        kept = frozen
    end = {"as_of": past["dates"][-1], "decided": {LIST: past["parts"]}}
    earned = track.follow(plan, [end, *(r for r in records if r["as_of"] > end["as_of"])], quotes)
    return pd.concat([kept, (kept.iloc[-1] * earned[earned.index > kept.index[-1]] / earned[:kept.index[-1]].iloc[-1]).round(2)])


def rivals(days: pd.DatetimeIndex) -> dict[str, pd.Series]:
    """The KOSPI and the lines of prices/benchmarks.py, distributions reinvested, in won: 100 on the first of `days`."""
    known, dollar = pd.read_csv(lake.GOLD_BENCHMARKS, index_col=0, parse_dates=True), load_usdkrw().dropna()

    def on_days(series: pd.Series) -> pd.Series:
        return series.reindex(series.index.union(days)).ffill()[days]
    out = {}
    for name, own in {"KOSPI": load_kospi_total_return(), **{name: known[name].dropna() for name in known}}.items():
        worth = on_days(own) * (on_days(dollar) if name in IN_DOLLARS else 1.0)
        out[name] = 100 * worth / worth.iloc[0]
        if out[name].isna().any():
            raise RuntimeError(f"{name} has no close on the days it is compared on")
    return out


def evidence(line: pd.Series, index: pd.Series, made: str) -> dict:
    """What the pages say about the line: the day the rule was made, for only what came after it is news, and the low end of
    what its yearly lead over the index may be, in %p. Below zero the lead may be luck."""
    m = study.measure(line.to_numpy()[1:] / line.iloc[0], index.to_numpy()[1:] / index.iloc[0], line.index[1:])
    return {"made": made, "low": round(m["gap"] - m["error"], 1)}


def page(line: pd.Series, others: dict[str, pd.Series]) -> dict:
    """gold/strategy/nav.json: every line at 100 the day before the first session."""
    return {"dates": [f"{d:%Y-%m-%d}" for d in line.index], "strategies": {LIST: [round(float(v), 2) for v in line]},
            "benchmarks": {name: [round(float(v), 2) for v in series] for name, series in others.items()}}


def _before(values: pd.Series) -> str:
    return f"{values.index[0] - pd.Timedelta(days=1):%Y-%m-%d}"


def main() -> int:
    if any(LIST in record.get("decided", {}) for record in logs()):
        print("the published line goes on from this backtest; a new one would change what has been shown")
        return 1
    found = spec.load(live.FOLLOWED)
    doc = backtest(found)
    replace_atomic(lake.GOLD_BACKTEST, lambda fh: json.dump(doc, fh, ensure_ascii=False, allow_nan=False))
    print(f"{found.key} on {doc['panel']}: {doc['dates'][1]} to {doc['dates'][-1]}, 100 became {doc['values'][-1]}, {sum(len(part['shares']) for part in doc['parts'])} places in shares at the end")
    return 0


if __name__ == "__main__":
    sys.exit(main())
