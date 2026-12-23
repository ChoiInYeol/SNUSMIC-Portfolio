"""Do the clubs' picks become multibaggers more often than shares that looked like them that day?

For the first buy report on a Korean share in a year: the highest close of the next `years` over the open after the report,
beside every share of the same fifth by market value, third by volatility and third by 12-month return on the report's day.
The interval comes from drawing whole shares again, since one share's reports overlap. A rise past the daily limit is a
corporate action the archive missed and is taken out. Prints a table; docs/ALPHA-FACTORY.md keeps the result.

    uv run python -m verdict.reports.multibagger          # about a minute; reads cache/marcap
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import polars as pl

from verdict import lake
from verdict.prices import marcap

YEAR, LEVELS = 250, (2, 3, 5, 10)


def market() -> tuple[pd.DatetimeIndex, np.ndarray, dict[str, np.ndarray]]:
    """Every ordinary KOSPI and KOSDAQ share since 2006: days, codes, and adjusted close, open and market value."""
    names = ["Code", "Name", "Date", "Open", "Close", "Changes", "Marcap", "Market"]
    table = (pl.concat([pl.from_pandas(marcap.year(y)[names]).with_columns(pl.col("Date").cast(pl.Datetime("us")), pl.col("Code", "Name", "Market").cast(pl.String), pl.col("Open", "Close", "Changes", "Marcap").cast(pl.Float64))
                        for y in range(marcap.ARCHIVE_START, marcap.ARCHIVE_END.year + 1)])
             .filter((pl.col("Close") > 0) & pl.col("Market").str.contains("KOSPI|KOSDAQ") & pl.col("Code").str.ends_with("0") & ~pl.col("Name").str.contains("스팩|리츠")).sort("Code", "Date"))
    base = pl.col("Close") - pl.col("Changes")
    ratio = base / pl.col("Close").shift(1).over("Code")
    sane = (ratio > 0) & ((pl.col("Close") / base - 1).abs() <= marcap.SCALE_LIMIT)
    table = (table.with_columns(ratio=pl.when(sane).then(ratio).otherwise(1.0).fill_null(1.0).fill_nan(1.0))
             .with_columns(later=pl.col("ratio").cum_prod(reverse=True).shift(-1, fill_value=1.0).over("Code"))
             .with_columns(close=pl.col("Close") * pl.col("later"), open=pl.when(pl.col("Open") > 0).then(pl.col("Open") * pl.col("later"))))
    days, row = np.unique(table["Date"].to_numpy(), return_inverse=True)
    codes, column = np.unique(table["Code"].to_numpy().astype(str), return_inverse=True)
    wide = {}
    for name, source in (("close", "close"), ("open", "open"), ("cap", "Marcap")):
        wide[name] = np.full((len(days), len(codes)), np.nan)
        wide[name][row, column] = table[source].to_numpy()
    days = pd.DatetimeIndex(days)
    held = pd.DataFrame(wide["close"]).ffill().to_numpy()
    rise = held[1:] / held[:-1]
    began = np.isfinite(wide["close"]).argmax(axis=0)
    jump = (rise > np.where(days[1:] < pd.Timestamp("2015-06-15"), 1.16, 1.31)[:, None]) & (np.arange(1, len(days))[:, None] - began > 2)
    scale = np.vstack([np.cumprod(np.where(jump, rise, 1.0)[::-1], axis=0)[::-1], np.ones((1, len(codes)))])
    return days, codes, wide | {"close": wide["close"] * scale, "open": wide["open"] * scale}


def firsts(days: pd.DatetimeIndex, codes: np.ndarray, entry: np.ndarray) -> list[tuple[int, int]]:
    """(day, share) of each share's first buy report in a year."""
    table = pd.read_csv(lake.GOLD_REPORT_PERFORMANCE, encoding="utf-8-sig", dtype={"ticker": str})
    table = table[(table["rating_class"] == "buy") & (table["market"] == "KR")].sort_values("report_date")
    at, last, out = {c: j for j, c in enumerate(codes)}, {}, []
    for ticker, day in zip(table["ticker"], pd.to_datetime(table["report_date"])):
        t = int(days.searchsorted(day, side="right")) - 1
        if ticker in at and 0 <= t < len(days) - 1 and np.isfinite(entry[t, at[ticker]]) and t - last.get(ticker, -YEAR) >= YEAR:
            last[ticker] = t
            out.append((t, at[ticker]))
    return out


def parts(values: np.ndarray, n: int) -> np.ndarray:
    return np.ceil(pd.Series(values).rank(pct=True).to_numpy() * n)


def main() -> int:
    days, codes, m = market()
    close = pd.DataFrame(m["close"])
    held, live = close.ffill(), np.isfinite(m["close"])
    entry = np.vstack([np.where(np.isfinite(m["open"][1:]), m["open"][1:], m["close"][1:]), np.full((1, len(codes)), np.nan)])
    swing = np.log(held).diff().rolling(120, min_periods=60).std().fillna(0.03).to_numpy()
    past = (held / held.shift(YEAR) - 1).fillna(0.0).to_numpy()
    events, rng = firsts(days, codes, entry), np.random.default_rng(1)
    print(f"{len(events)} first reports, {days[0]:%Y-%m-%d} to {days[-1]:%Y-%m-%d}\nyears  times   n  hits  report%  alike%  gap 95%")
    for years in (1, 2, 3):
        best = close[::-1].rolling(YEAR * years, min_periods=1).max()[::-1].shift(-1).to_numpy()
        gaps, own, alike, share = [], [], [], []
        for t, j in events:
            if t + YEAR * years >= len(days) - 1:
                continue
            times = best[t] / entry[t]
            ok = np.isfinite(times) & live[t] & np.isfinite(m["cap"][t])
            same = ok.copy()
            for values, n in ((m["cap"][t], 5), (swing[t], 3), (past[t], 3)):
                place = parts(np.where(ok, values, np.nan), n)
                same &= place == place[j]
            same[j] = False
            if same.any():
                own.append([times[j] >= k for k in LEVELS])
                alike.append([(times[same] >= k).mean() for k in LEVELS])
                share.append(j)
        own, alike, share = np.array(own, float), np.array(alike), np.array(share)
        rows = {j: np.flatnonzero(share == j) for j in np.unique(share)}
        for _ in range(1000):
            drawn = np.concatenate([rows[j] for j in rng.choice(list(rows), len(rows))])
            gaps.append((own[drawn] - alike[drawn]).mean(axis=0))
        low, high = np.percentile(gaps, [2.5, 97.5], axis=0)
        for k, level in enumerate(LEVELS):
            print(f"{years:>5} {level:>6} {len(own):>4} {int(own[:, k].sum()):>5} {100 * own[:, k].mean():>8.1f} {100 * alike[:, k].mean():>7.1f}  {100 * low[k]:+.1f} ~ {100 * high[k]:+.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
