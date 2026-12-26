"""Both studies together: what the evening decision, the tilt, the mix, the loan and its price each add, on the same days.

Every line enters as a curve.Curve, so nothing here knows where it came from. The tilts were decided in the evening, so the line
they are held against is the evening one, not the published one.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from verdict import lake
from verdict.files import replace_atomic
from verdict.research import curve, funding, manifest

BASE = "evening"
WEIGHTS = {"D100": (1.0, 0.0), "M100": (0.5, 0.5), "M125": (0.625, 0.625), "M150": (0.75, 0.75), "D150": (1.5, 0.0), "D50N100": (0.5, 1.0)}
RATES = (0.0, 0.045, 0.08, 0.094)
STEP_RATES = (0.045, 0.08, 0.094)
IDLE = 0.03  # a year on money that is not invested, as elsewhere in the package
FEE = 0.001


def lines(as_of: str) -> dict[str, curve.Curve]:
    """The published line, the evening one, and every tilted one the earnings study saved from 2020 on."""
    if not (curve.FOLDER / f"{BASE}.csv").exists():
        raise SystemExit("먼저 `uv run va research earnings`로 저녁에 판단한 수익곡선을 만드세요")
    tilted = {p.stem: curve.load(p.stem) for p in sorted(curve.FOLDER.glob("tilt_*.csv")) if not p.stem.endswith("_long")}
    return {"published": curve.published(as_of)["dual"], BASE: curve.load(BASE)} | tilted


def same_days(found: dict[str, curve.Curve], index: curve.Curve) -> dict[str, pd.DataFrame]:
    """Each line beside the Nasdaq 100 on the days all of them have, 1 on the first."""
    days = index.values.index
    for one in found.values():
        days = days.intersection(one.values.index)
    return {name: pd.DataFrame({"dual": one.values[days] / one.values[days[0]], "ndx": index.values[days] / index.values[days[0]]}) for name, one in found.items()}


def grid(parts: dict[str, pd.DataFrame]) -> pd.DataFrame:
    rows = []
    for name, two in parts.items():
        for portfolio, weights in WEIGHTS.items():
            for rate in RATES if sum(weights) > 1 else (0.0,):
                held = funding.hold(two, weights, rate, FEE)
                rows.append({"line": name, "portfolio": portfolio, "rate": 100 * rate, **curve.measure(held.equity), "interest": held.interest, "turnover": held.turnover})
    return pd.DataFrame(rows)


def steps(parts: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """One change after another, from the published line to a borrowed mix: what each adds to the yearly growth and to the deepest fall."""
    rows = []
    for tilt in [name for name in parts if name.startswith("tilt_")]:
        for rate in STEP_RATES:
            chain = [("published", parts["published"], (1.0, 0.0), 0.0, 0.0), ("decided in the evening", parts[BASE], (1.0, 0.0), 0.0, 0.0), ("tilt", parts[tilt], (1.0, 0.0), 0.0, 0.0),
                     ("half Nasdaq 100", parts[tilt], (0.5, 0.5), 0.0, 0.0), ("1.5x, loan and trades free", parts[tilt], (0.75, 0.75), 0.0, 0.0),
                     ("interest", parts[tilt], (0.75, 0.75), rate, 0.0), ("trades 0.1%", parts[tilt], (0.75, 0.75), rate, FEE)]
            before = None
            for step, two, weights, at, fee in chain:
                m = curve.measure(funding.hold(two, weights, at, fee).equity)
                rows.append({"tilt": tilt, "rate": 100 * rate, "step": step, "cagr": m["cagr"], "mdd": m["mdd"], "adds": None if before is None else m["cagr"] - before["cagr"], "adds_mdd": None if before is None else m["mdd"] - before["mdd"]})
                before = m
    return pd.DataFrame(rows)


def same_risk(parts: dict[str, pd.DataFrame], rate: float = 0.08) -> pd.DataFrame:
    """Every mix brought to the daily swing of the evening line alone: more of a calm one on a loan, less of a wild one with the rest in cash. A diagnosis, not a proposal."""
    target = curve.measure(parts[BASE]["dual"])["vol"]
    rows = []
    for name, two in parts.items():
        for portfolio in ("D100", "M100", "D50N100"):
            shape = [w / sum(WEIGHTS[portfolio]) for w in WEIGHTS[portfolio]]
            low, high = 0.2, 4.0
            for _ in range(30):
                size = (low + high) / 2
                held = funding.hold(two, [size * w for w in shape], rate if size > 1 else IDLE, FEE)
                low, high = (size, high) if curve.measure(held.equity)["vol"] < target else (low, size)
            rows.append({"line": name, "portfolio": portfolio, "size": size, **curve.measure(held.equity)})
    return pd.DataFrame(rows)


def write(table: pd.DataFrame, name: str, study: str = "compare") -> Path:
    path = manifest.OUT / study / f"{name}.csv"
    replace_atomic(path, lambda fh: table.round(6).to_csv(fh, index=False, lineterminator="\n"))
    return path


def main(argv: list[str]) -> int:
    as_of = manifest.plan()["as_of"]
    found = lines(as_of)
    parts = same_days(found, curve.published(as_of)["ndx"])
    days = parts[BASE].index
    tables = {"grid": grid(parts), "steps": steps(parts), "same_risk": same_risk(parts)}
    paths = [write(table, name) for name, table in tables.items()]
    manifest.record("compare", paths, {"days": len(days), "from": f"{days[0]:%Y-%m-%d}", "to": f"{days[-1]:%Y-%m-%d}", "lines": {name: one.coverage for name, one in found.items()}})
    g = tables["grid"]
    print(f"{days[0]:%Y-%m-%d}부터 {days[-1]:%Y-%m-%d}까지 {len(days):,}일. 칸은 CAGR / MDD (%), 신용의 이자 연 8%, 매달 말 비중을 다시 맞출 때 0.1%\n")
    shown = g[(g.rate == 8) | g.portfolio.isin(["D100", "M100"])]
    print(shown.assign(cell=[f"{c:.2f} / {m:.1f}" for c, m in zip(shown.cagr, shown.mdd)]).pivot(index="line", columns="portfolio", values="cell")[list(WEIGHTS)].reindex(parts).to_string())
    print("\n하나씩 더할 때 CAGR의 변화 (%p), 이자 8%")
    s = tables["steps"]
    print(s[s.rate == 8].pivot(index="tilt", columns="step", values="adds")[s.step.unique()[1:]].round(2).to_string())
    print("\n저녁에 판단한 듀얼 모멘텀과 같은 출렁임으로 맞추면")
    print(tables["same_risk"][["line", "portfolio", "size", "cagr", "mdd"]].round(2).to_string(index=False))
    print(f"\n표: {lake.rel(paths[0].parent)}")
    return 0
