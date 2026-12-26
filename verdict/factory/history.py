"""The daily value of each followed strategy since 2020, beside what a reader could have held instead.

Until a rule was published its line is a backtest, run once on every share that could be bought at the time and kept
(followed.py says where): that takes private prices, and running it again would change what had been shown. From there the
line goes on with what was decided and published (factory/track.py). A session once shown keeps its value, but for the last
one, on which New York had not closed yet.

A line of a handful of shares would tell the private prices themselves. So the shares of a rule that holds fewer than FEWEST
are chosen on the private ones and valued on Yahoo's, dividends included.

    uv run python -m verdict.factory.history top3    # once, before the first evening of a new rule
"""
from __future__ import annotations

import json
import sys

import numpy as np
import pandas as pd

from verdict import lake
from verdict.backtest.config import SIM_START
from verdict.factory import live, panel, study, track
from verdict.factory.followed import FOLLOWED, Followed
from verdict.files import replace_atomic
from verdict.market.shares import FEWEST
from verdict.portfolio.idea_record import decided, logs
from verdict.prices.fetch import fetch_prices_cached, prefetch_us_prices
from verdict.prices.indices import load_kospi_total_return, load_usdkrw

IN_DOLLARS = ("NASDAQ100", "SP500", "US_TOP10")
BEGIN = pd.Timestamp(SIM_START) - pd.Timedelta(days=1)  # 100 on this evening


def backtest(one: Followed) -> dict:
    """The line at 100 the day before SIM_START, and what each part of the money holds at its end."""
    p, records = panel.load(one.plan.universe), choices(one)
    end = f"{p.days[-1]:%Y-%m-%d}"
    if one.plan.hold < FEWEST:
        begun = {"as_of": f"{BEGIN:%Y-%m-%d}", "parts": decided(records, f"{BEGIN:%Y-%m-%d}")}
        later = [r for r in records if r["as_of"] > begun["as_of"]]
        values = track.follow(one, [begun, *later], _on_yahoo({s for r in (begun, *later) for part in r["parts"].values() for s in part["shares"]}, p.days[-1]))
    else:
        values = pd.Series(study.run(one.plan)["values"], index=p.days[p.first:])
    own = 100 * values[pd.Timestamp(SIM_START):] / values[:BEGIN].iloc[-1]
    return {"made": one.spec.doc["made"], "panel": p.id, "parts": [part for _, part in sorted(decided(records, end).items())],
            "dates": [f"{own.index[0] - pd.Timedelta(days=1):%Y-%m-%d}", *(f"{d:%Y-%m-%d}" for d in own.index)], "values": [100.0, *(round(float(v), 2) for v in own)]}


def choices(one: Followed) -> list[dict]:
    """Every decision of the rule on its panel, told as idea_record.logs tells the published ones. Where equal parts are only made anew
    with another list, one that changes nothing is left out: the day of the last one is then the day from which the account runs."""
    plan, p, score, out = one.plan, panel.load(one.plan.universe), study.scored(one.plan), []
    for after in plan.after:
        held: list[str] = []
        ends = study.ends(plan.universe, plan.rebalance, after).copy()
        ends[-1] |= live.period_ended(plan, p.days[-1].date(), after) == p.days[-1].date()  # days alone do not say that a period is over
        for t in np.flatnonzero(ends)[np.flatnonzero(ends) >= p.first - 1]:
            ok, before = np.flatnonzero(np.isfinite(score[t])), held
            held = live.chosen(plan, [p.shares[j] for j in ok[np.argsort(-score[t, ok], kind="mergesort")]], set(before))
            if plan.reweight == 2 and out and set(held) == set(before):
                continue
            out.append((t, {"after": after, "day": f"{p.days[t]:%Y-%m-%d}", "shares": held}))
    return [{"as_of": part["day"], "parts": {part["after"]: part}} for _, part in sorted(out, key=lambda pair: pair[0])]


def _on_yahoo(shares: set[str], end: pd.Timestamp) -> live.Quotes:
    """These American shares on the prices of the evening's batch, asked for as far back as the line goes."""
    since = BEGIN - pd.DateOffset(months=1)
    prefetch_us_prices({share[3:]: since.date() for share in shares}, end.date())
    if missing := [share for share in sorted(shares) if fetch_prices_cached("US", share[3:], since.date(), end.date(), 1.0).empty]:
        raise RuntimeError(f"Yahoo has no prices of {', '.join(missing)}")
    return live.recent(end, since, shares)


def past(one: Followed) -> dict:
    return json.loads(one.backtest.read_text(encoding="utf-8"))


def line(one: Followed, past: dict, records: list[dict], quotes: live.Quotes) -> pd.Series:
    """The backtest to its end, then what followed. The sessions shown before stay as they were. The account of the end is built up
    again from the days its parts were last decided on, so that it goes on with the same shares at the same weights."""
    nav, frozen = json.loads(lake.GOLD_NAV.read_text(encoding="utf-8")), pd.Series(past["values"], index=pd.to_datetime(past["dates"]))
    shown = pd.Series(nav["strategies"].get(one.key), index=pd.to_datetime(nav["dates"]), dtype=float)
    kept = shown[shown.index < min(shown.index[-1], quotes.days[-1])]
    if len(kept) < len(frozen) or not kept.iloc[:len(frozen)].equals(frozen):  # the line of another rule, or of this one's first evening
        kept = frozen
    ends = [{"as_of": part["day"], "parts": {part["after"]: part}} for part in sorted(past["parts"], key=lambda part: part["day"])]
    earned = track.follow(one, [*ends, *(r for r in records if r["as_of"] > past["dates"][-1])], quotes)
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


def page(lines: dict[str, pd.Series], others: dict[str, pd.Series]) -> dict:
    """gold/strategy/nav.json: every line on the same days, at 100 the day before the first session."""
    days = next(iter(lines.values())).index
    if apart := [key for key, line in lines.items() if not line.index.equals(days)]:
        raise RuntimeError(f"the lines are not of the same days: {', '.join(apart)}")
    return {"dates": [f"{d:%Y-%m-%d}" for d in days], "strategies": {key: [round(float(v), 2) for v in line] for key, line in lines.items()},
            "benchmarks": {name: [round(float(v), 2) for v in series] for name, series in others.items()}}


def main(argv: list[str]) -> int:
    one = {one.key: one for one in FOLLOWED}[argv[0]]
    if logs(one):
        print("the published line goes on from this backtest; a new one would change what has been shown")
        return 1
    doc = backtest(one)
    replace_atomic(one.backtest, lambda fh: json.dump(doc, fh, ensure_ascii=False, allow_nan=False))
    print(f"{one.file} on {doc['panel']}: {doc['dates'][1]} to {doc['dates'][-1]}, 100 became {doc['values'][-1]}, {sum(len(part['shares']) for part in doc['parts'])} places in shares at the end")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
