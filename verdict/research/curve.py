"""A line of daily values in won, and what has to be known about it before money may be weighted by it.

The earnings study writes such lines and the financing study reads them; neither knows how the other makes its numbers.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

from verdict import lake
from verdict.files import replace_atomic

FOLDER = lake.RESEARCH_CACHE / "curves"
YEAR = 365.25


@dataclass(frozen=True)
class Curve:
    name: str
    values: pd.Series                # by day, 1 on the first
    basis: str                       # what the return holds: with dividends or without
    valued: str                      # which close of each market a day's value is taken at
    traded: str                      # the first price an order decided on a day can get
    costs: tuple[str, ...]           # what has been paid already, so that nobody charges it again
    turnover: float                  # % of the money a year, purchases and sales halved
    as_of: str                       # nothing later was used
    currency: str = "KRW"
    coverage: dict = field(default_factory=dict)  # what the line rests on, in counts
    missing: tuple[str, ...] = ()    # days without a value of their own: the last one stands

    def __post_init__(self) -> None:
        v = self.values
        if self.currency != "KRW":
            raise ValueError(f"{self.name}: a line is in won, not {self.currency}")
        if not isinstance(v.index, pd.DatetimeIndex) or not v.index.is_monotonic_increasing or not v.index.is_unique or len(v) < 2:
            raise ValueError(f"{self.name}: the days must rise, each once")
        if not np.isfinite(v.to_numpy(float)).all() or (v <= 0).any():
            raise ValueError(f"{self.name}: a value is missing or not above zero; carry the last one and name the day in `missing`")
        if abs(float(v.iloc[0]) - 1) > 1e-12:
            raise ValueError(f"{self.name}: a line starts at 1")
        if v.index[-1] > pd.Timestamp(self.as_of):
            raise ValueError(f"{self.name}: has days after its cutoff {self.as_of}")

    def between(self, start: str | pd.Timestamp, end: str | pd.Timestamp) -> Curve:
        """The same line from the last day up to `start` to `end`, at 1 again."""
        first = self.values.index[max(self.values.index.searchsorted(pd.Timestamp(start), side="right") - 1, 0)]
        part = self.values[first:pd.Timestamp(end)]
        return Curve(**{**self.__dict__, "values": part / part.iloc[0], "missing": tuple(d for d in self.missing if d >= f"{first:%Y-%m-%d}")})


def save(curve: Curve, folder: Path = FOLDER) -> Path:
    """{name}.json holds everything but the values, {name}.csv the values: a spreadsheet can read either."""
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{curve.name}.csv"
    about = {k: v for k, v in asdict(curve).items() if k != "values"}
    replace_atomic(path.with_suffix(".json"), lambda fh: json.dump(about, fh, ensure_ascii=False, indent=1))
    replace_atomic(path, lambda fh: fh.write("date,value\n" + "".join(f"{day:%Y-%m-%d},{value:.10f}\n" for day, value in curve.values.items())))
    return path


def load(name: str, folder: Path = FOLDER) -> Curve:
    path = folder / f"{name}.csv"
    about = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
    values = pd.read_csv(path, index_col="date", parse_dates=True)["value"]
    return Curve(values=values / values.iloc[0], **{**about, "costs": tuple(about["costs"]), "missing": tuple(about["missing"])})


def published(as_of: str) -> dict[str, Curve]:
    """The followed strategy and the Nasdaq 100 as the site shows them (gold/strategy/nav.json), both in won."""
    nav = json.loads(lake.GOLD_NAV.read_text(encoding="utf-8"))
    days = pd.to_datetime(nav["dates"])
    same_day = "the closes of that date in Seoul and in New York, which a reader knows the next morning"

    def line(name: str, values: list[float], **about) -> Curve:
        own = pd.Series(values, index=days, dtype=float)[:pd.Timestamp(as_of)]
        return Curve(name, own / own.iloc[0], valued=same_day, as_of=as_of, **about)
    return {"dual": line("dual", nav["strategies"]["dual"], basis="shares without dividends, the all-weather funds with them", traded="the next open of each market",
                         costs=("buy 0.1%", "sell 0.1% and 0.2% tax", "funds 0.1% each way"), turnover=float("nan")),
            "ndx": line("ndx", nav["benchmarks"]["NASDAQ100"], basis="with dividends", traded="not traded: an index in won, not hedged", costs=(), turnover=0.0)}


def measure(values: pd.Series) -> dict:
    """What a line did. Yearly growth by the days that passed, the fall on daily closes, how long the deepest fall took to
    make good (None: not yet, and then the days so far), and the worst twelve months."""
    v, days = values.to_numpy(float), values.index
    years = (days[-1] - days[0]).days / YEAR
    high = np.maximum.accumulate(v)
    low = int((v / high).argmin())
    top = int(np.flatnonzero(v[:low + 1] == high[low])[0])
    again = np.flatnonzero(v[low:] >= high[low])
    before = days.searchsorted(days - pd.DateOffset(years=1), side="right") - 1
    whole = before >= 0
    return {"multiple": float(v[-1] / v[0]), "cagr": float(100 * ((v[-1] / v[0]) ** (1 / years) - 1)), "mdd": float(100 * (v[low] / high[low] - 1)),
            "vol": float(100 * np.std(v[1:] / v[:-1] - 1, ddof=1) * 252 ** .5), "peak": f"{days[top]:%Y-%m-%d}", "trough": f"{days[low]:%Y-%m-%d}",
            "recovery_days": int((days[low + again[0]] - days[top]).days) if len(again) else None, "not_yet_days": None if len(again) else int((days[-1] - days[top]).days),
            "worst_year": float(100 * (v[whole] / v[before[whole]] - 1).min()) if whole.any() else None}
