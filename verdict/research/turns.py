"""Where the conclusions about borrowing turn round: the growth, the rate and the month at which a loan stops paying.

    uv run va research turns

Written after the results were seen, to show what they rest on. Nothing here chose a rule.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from itertools import product

import numpy as np
import pandas as pd

from verdict import lake
from verdict.research import curve, funding, goal, manifest, rates

OUT = manifest.OUT / "turns"
PAIR, LOANS = funding.PAIR, [r / 100 for r in funding.P["fixed"]]
ONCE = 100.0             # million won, borrowed on the first day
FIGURES = ("reached", "finished", "median", "worst_tenth", "mean_of_worst_tenth", "counted_to_goal")
MARGIN = 0.08            # of the futures held, in cash: a Korean broker asked 7.8% on 2026-12-07


def grows(world: pd.DataFrame, weights, rate: float, inside: float) -> float:
    """% a year of one choice of goal.py in a world of goal.py."""
    if weights[4]:
        return curve.measure(funding.hold(world[["dual", "ndx", "futures"]], (weights[0], weights[1], weights[4]), rate, dollar=world["won"], futures=("futures", inside)).equity)["cagr"]
    return curve.measure(funding.hold(world[["dual", "ndx", "twice", "thrice"]], weights[:4], rate).equity)["cagr"]


def expected() -> pd.DataFrame:
    """% a year of every choice, had the months since 2008 been as they were, had half of the lead over the KOSPI been luck, or had half and half earned 10%."""
    past, inside = goal.history(goal.FROM["2008"]), goal.inside_now()
    worlds = {kind: goal.assumed(past, kind, inside) for kind in goal.RETURNS}
    return pd.DataFrame([{"portfolio": c["portfolio"], "way": c["way"], "rate": 100 * c["rate"] if c["way"] == "loan" else None, **{kind: grows(world, c["weights"], c["rate"], inside) for kind, world in worlds.items()}}
                         for c in goal.choices() if c["rule"] == "always"])


def asked(lines: dict[str, pd.DataFrame], wanted=(20.0, 25.0)) -> pd.DataFrame:
    """% a year the mix must earn without a loan for the borrowed one to earn so much; the swings as they were."""
    rows = []
    for since, parts in lines.items():
        for name in ("M125", "M150", "M200"):
            for rate in LOANS:
                for aim in wanted:
                    off = funding.crossing(lambda g: curve.measure(funding.hold(funding.slowed(parts[PAIR], g), funding.ALL[name], rate).equity)["cagr"] - aim, -0.3, 0.3)
                    rows.append({"since": since, "portfolio": name, "rate": 100 * rate, "wanted": aim, "needs": None if off is None else curve.measure(funding.hold(funding.slowed(parts[PAIR], off), funding.plain(funding.ALL[name]), 0.0).equity)["cagr"]})
    return pd.DataFrame(rows)


def limits(step: float = 0.01, top: float = 0.20) -> pd.DataFrame:
    """The loan's rate, % a year, above which each figure of the saver is worse than with half and half and no loan: always so much, or 100 million once. After tax,
    from 2008, three and twelve months in a row; reckoned at every point from 0 to 20% and read between them. None: better or worse at every rate."""
    past, inside, save = goal.history(goal.FROM["2008"]), goal.inside_now(), goal.savings()
    paid_in, draws = goal.S["start"] + float(save.sum()), {block: goal.draws(len(past.index.to_period("M").unique()) - 1, block) for block in (3, 12)}
    worlds, at = {kind: goal.assumed(past, kind, inside) for kind in goal.RETURNS}, np.arange(0, top + step / 2, step)

    def saver(block: int, kind: str, name: str, rate: float) -> dict:
        draw = draws[block]
        if name != "once":
            return goal.told(goal.lives(worlds[kind], draw, (*funding.ALL[name], 0.0, 0.0, 0.0), rate, taxed=True), paid_in)
        found = goal.lives(worlds[kind], draw, (*funding.ALL["M100"], 0.0, 0.0, 0.0), 0.0, taxed=True, save=save - ONCE * rate / 12, start=goal.S["start"] + ONCE, goal=goal.GOAL + ONCE)
        found[:, [0, 5]] -= ONCE
        return goal.told(found, paid_in)
    names = ("M125", "M150", "D50N100", "N150", "once")
    jobs = [(block, kind, name, rate) for block in draws for kind in worlds for name in names for rate in at] + [(block, kind, "M100", 0.0) for block in draws for kind in worlds]
    with ThreadPoolExecutor(goal.THREADS) as pool:
        found = dict(zip(jobs, pool.map(lambda job: saver(*job), jobs)))
    rows = []
    for block, kind, name in product(draws, worlds, names):
        row = {"block": block, "returns": kind, "portfolio": name}
        for figure in FIGURES:
            more = np.array([found[block, kind, name, rate][figure] - found[block, kind, "M100", 0.0][figure] for rate in at])
            last = np.flatnonzero((more[:-1] > 0) & (more[1:] <= 0))
            row[figure] = 100 * float(at[last[0]] + step * more[last[0]] / (more[last[0]] - more[last[0] + 1])) if len(last) else None
        rows.append(row)
    return pd.DataFrame(rows)


def by_month(parts: pd.DataFrame) -> pd.DataFrame:
    """The lines at each month's last close, with the first day before them."""
    return pd.concat([parts.iloc[:1], parts.groupby(parts.index.to_period("M")).last()], ignore_index=True)


def why(lines: dict[str, pd.DataFrame], rate: float = 0.08) -> pd.DataFrame:
    """What the same loan adds to each part, in points a year and by whole months: the exposure, had every month earned the average; what the swings between
    the months take from that; the interest."""
    rows = []
    for since, parts in lines.items():
        years = (parts.index[-1] - parts.index[0]).days / curve.YEAR
        both = parts[PAIR].assign(half=funding.hold(parts[PAIR], (0.5, 0.5), 0.0).equity)
        month = by_month(both).pct_change().dropna()

        def yearly(moves) -> float:
            return 100 * float(np.exp(np.log1p(moves).sum() / years) - 1)
        for part, name in (("dual", "D150"), ("ndx", "N150"), ("half", "M150")):
            x = month[part]
            one, free, paid, even = yearly(x), yearly(1.5 * x), yearly(1.5 * x - 0.5 * rate / 12), np.full(len(x), x.mean())
            exposure = yearly(1.5 * even) - yearly(even)
            rows.append({"since": since, "portfolio": name, "exposure": exposure, "swings": free - one - exposure, "interest": paid - free, "left": paid - one, "monthly_swing": 100 * float(x.std()) * 12 ** 0.5,
                         "daily_swing": curve.measure(both[part])["vol"]})
    return pd.DataFrame(rows)


def worst_months(parts: pd.DataFrame) -> pd.DataFrame:
    """The deepest months since 2008: the lowest close against the last close of the month before, which is what a loan set then has to bear, and the month's end."""
    lines = parts[PAIR].assign(half=funding.hold(parts[PAIR], (0.5, 0.5), 0.0).equity, kospi=goal.kospi(parts.index))
    month = lines.groupby(lines.index.to_period("M"))
    before = month.last().shift().fillna(lines.iloc[0])
    low, end = 100 * (month.min() / before - 1), 100 * (month.last() / before - 1)
    return pd.DataFrame([{"line": name, "lowest_close": low[name].min(), "its_month": str(low[name].idxmin()), "month_end": end[name].min(), "that_month": str(end[name].idxmin())} for name in lines])


def short_of_margin(lines: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """QQQ with futures for the rest: closes at which the cash beside the futures was under their margin, and the most that had to be added, % of the money."""
    rows = []
    for since, parts in lines.items():
        months, carry = parts.index.to_period("M"), rates.loans(parts.index)["futures"]
        for name in ("M125", "M150", "D50N100"):
            dual, ndx = funding.ALL[name]
            own, held = (dual, 1 - dual - funding.SPARE), dual + ndx - 1 + funding.SPARE
            worth = funding.hold(parts[["dual", "QQQ", "ndx"]], (*own, held), rates.IDLE, dollar=parts["won"], futures=("ndx", carry)).equity
            base = parts[["dual", "QQQ", "ndx"]].assign(worth=worth).groupby(months).last().shift().reindex(months).set_axis(parts.index).fillna(parts.iloc[0].reindex(["dual", "QQQ", "ndx"]).to_dict() | {"worth": 1.0})
            since_then = parts[["dual", "QQQ", "ndx"]] / base[["dual", "QQQ", "ndx"]]
            futures, cash = held * base["worth"] * since_then["ndx"], worth - base["worth"] * (own[0] * since_then["dual"] + own[1] * since_then["QQQ"])
            last = pd.Series(months, parts.index) != pd.Series(months, parts.index).shift(-1)  # on a month's last close the weights are set anew
            missing = (MARGIN * futures - cash)[~last & (cash < MARGIN * futures)]
            rows.append({"since": since, "portfolio": name, "closes": len(missing), "months": missing.index.to_period("M").nunique(), "most": 100 * float((missing / worth[missing.index]).max()) if len(missing) else 0.0})
    return pd.DataFrame(rows)


def main(argv: list[str]) -> int:
    lines = {"2020": funding.published(), "2008": funding.since_2008()}
    tables = {"expected": expected(), "asked": asked(lines), "limits": limits(), "why": why(lines), "worst_months": worst_months(lines["2008"]), "short_of_margin": short_of_margin(lines)}
    OUT.mkdir(parents=True, exist_ok=True)
    for name, table in tables.items():
        table.to_csv(OUT / f"{name}.csv", index=False, float_format="%.6f", encoding="utf-8-sig", lineterminator="\n")
        print(f"\n{name}\n{table.round(2).to_string(index=False)}")
    manifest.record("turns", [OUT / f"{name}.csv" for name in tables], {}, ["reckoned after the results were seen"])
    print(f"\n표 {len(tables)}개: {lake.rel(OUT)}")
    return 0
