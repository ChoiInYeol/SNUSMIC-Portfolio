"""Small Korean shares that fell most in December, bought when those who must sell before the year ends are done.

    uv run va research yearend         # every year-end since 2007 beside all small shares, lots drawn from them and the KOSPI
    uv run va research yearend list    # the coming list, from the last closes kept here; asks Yahoo for the shares near the cut. Written once

Who holds much of one company on the year's last settlement day pays tax on its gains, so large private holders sell until the third-last
session and buy back in January. Funds are too large for companies this small. The rule was written on 2026-12-26, before its first
result, by an agent asked to look for forced sellers; the listing rules in fits() came after it, from outside. It is judged on the
year-ends to come (docs/ALPHA-FACTORY.md). Nothing here belongs to a followed strategy.
"""
from __future__ import annotations

import datetime as dt
import time

import numpy as np
import pandas as pd

from verdict import lake
from verdict.prices import marcap, yahoo
from verdict.prices.indices import load_kospi_total_return

OUT, SEED = lake.RESEARCH_CACHE / "out" / "yearend", 20261226
MADE, FIRST, LAST = "2026-12-26", 2007, 2025
FALLEN, SMALLEST, JANUARY = 0.2, 2e10, 10        # the fifth that fell most; won of market value; sessions of January until the sale
PENNY, KOSPI_SMALLEST = 1_000, 3e10              # since 2026-07 thirty sessions below either put a share under supervision (KOSDAQ: 20 billion)
COST, WIDTH, LOTS = 0.006, 50, 1_000             # both ways with tax and slippage; shares a person can buy in one evening
NEAR, AT_ONCE = 0.32, 40                         # the part of the small shares asked from Yahoo, so many at a time


def fits(fell: pd.Series, value: pd.Series, price: pd.Series, traded: pd.Series, kospi: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Which shares are small and could be bought, and which of them are on the list: all as they stood the evening before."""
    there = value.notna() & fell.notna()
    small = there & (value < value[there].median()) & (value > SMALLEST) & (traded > 0)
    return small, small & (fell <= fell[small].quantile(FALLEN)) & (price >= PENNY) & ~(kospi & (value < KOSPI_SMALLEST))


def ordinary(codes: pd.Index, names: pd.Series) -> np.ndarray:
    return np.array([code.endswith("0") for code in codes]) & ~names.astype(str).str.contains("스팩|리츠|기업인수목적").to_numpy()


def season(year: int) -> dict[str, pd.DataFrame]:
    """Session x share from the middle of November to the end of January. `line` grows by each close over its own base price, as the exchange adjusts it."""
    rows = pd.concat([marcap.year(year), marcap.year(year + 1)])
    rows = rows[rows["Date"].between(f"{year}-11-15", f"{year + 1}-01-31") & (rows["Close"] > 0)]
    one = rows.drop_duplicates("Code", keep="last").set_index("Code")
    rows = rows[rows["Code"].isin(one.index[ordinary(one.index, one["Name"])])]
    wide = {name: rows.pivot(index="Date", columns="Code", values=name) for name in ("Close", "Changes", "Volume", "Marcap")}
    wide["line"] = (wide["Close"] / (wide["Close"] - wide["Changes"])).fillna(1.0).cumprod()
    return wide | {"kospi": one["Market"].astype(str).eq("KOSPI").reindex(wide["Close"].columns)}


def rounds(first: int = FIRST, last: int = LAST) -> pd.DataFrame:
    """One row for each year-end, % before costs: decided on the close of the fourth-last session, bought at the close of the third-last."""
    lots, rows, kospi = np.random.default_rng(SEED), [], load_kospi_total_return()
    for year in range(first, last + 1):
        seen = season(year)
        days = seen["line"].index
        old, new = days[days.year == year], days[days.year == year + 1]
        eve, bought, november, sold = old[-4], old[-3], old[old.month == 11][-1], new[JANUARY - 1]
        fell, value = seen["line"].loc[eve] / seen["line"].loc[november] - 1, seen["Marcap"].loc[eve].where(seen["Marcap"].loc[november].notna())
        small, chosen = fits(fell, value, seen["Close"].loc[eve], seen["Volume"].loc[eve].fillna(0), seen["kospi"])
        chosen &= seen["Volume"].loc[bought].fillna(0) > 0
        grew = seen["line"].loc[sold] / seen["line"].loc[bought] - 1
        some = np.array([grew[lots.choice(np.array(grew.index[chosen]), min(WIDTH, int(chosen.sum())), replace=False)].mean() for _ in range(LOTS)])
        like = np.array([grew[lots.choice(np.array(grew.index[small]), int(chosen.sum()), replace=False)].mean() for _ in range(LOTS)])
        rows.append({"year": year, "decided": eve.date(), "bought": bought.date(), "sold": sold.date(), "shares": int(chosen.sum()), "fell": fell[chosen].mean(), "list": grew[chosen].mean(), "middle_share": grew[chosen].median(),
                     "worst_share": grew[chosen].min(), "fifty_unlucky_tenth": np.quantile(some, 0.1), "all_small": grew[small].mean(), "lots_behind": (like < grew[chosen].mean()).mean(), "kospi": kospi.asof(sold) / kospi.asof(bought) - 1})
    table = pd.DataFrame(rows)
    share = [name for name in table if name not in ("year", "decided", "bought", "sold", "shares")]
    return table.assign(**{name: 100 * table[name] for name in share})


def day_of(day: dt.date) -> pd.DataFrame:
    """Every share's close, change, number of shares and volume on one session, from the exchange's daily listing or the archive."""
    if day > marcap.ARCHIVE_END:
        return marcap.listing(day)
    rows = marcap.year(day.year)
    rows = rows[rows["Date"] == pd.Timestamp(day)].set_index("Code")
    return rows.assign(Stocks=rows["Marcap"] / rows["Close"])


def seen_before(today: dt.date) -> list[dt.date]:
    """The sessions since the end of November that are kept here."""
    days = [day.date() for day in pd.bdate_range(dt.date(today.year, 11, 20), today - dt.timedelta(days=1))]
    return [day for day in days if (listed := day_of(day)) is not None and len(listed)]


def coming(sessions: list[dt.date]) -> pd.DataFrame:
    """The list as of the last of the sessions. The listing's closes may be from before the bell, so shares near the cut take Yahoo's; one whose base
    price was not the close before (a split, a rights issue) is left out."""
    start, end = [day for day in sessions if day.month == 11][-1], sessions[-1]
    now, then = day_of(end), day_of(start)
    now = now[ordinary(now.index, now["Name"]) & now.index.isin(then.index)]
    price, before = now["Close"].astype(float), then["Close"].reindex(now.index).astype(float)
    value, fell = price * now["Stocks"], price / before - 1
    around = (value < 1.05 * value.median()) & (value > 0.95 * SMALLEST)
    near = fell[around & (fell <= fell[around].quantile(NEAR))].index
    symbols = {code: code + marcap.YAHOO_SUFFIX[marcap.MARKETS[now["Market"][code]]] for code in near}
    bars = []
    for i in range(0, len(near), AT_ONCE):
        bars.append(yahoo.daily([symbols[code] for code in near[i:i + AT_ONCE]], start, end, adjusted=False)["Close"])
        time.sleep(5)
    closes = pd.concat(bars, axis=1).rename(columns={symbol: code for code, symbol in symbols.items()})
    changed = {code for before_it, day in zip(closes.index[:-1], closes.index[1:]) for listed in [day_of(day.date())] if listed is not None
               for code in closes if code in listed.index and abs((listed["Close"][code] - listed["Changes"][code]) / closes.loc[before_it, code] - 1) > 0.004}
    kept = closes.columns.difference(list(changed))
    price[kept], fell[kept] = closes.iloc[-1][kept], closes.iloc[-1][kept] / closes.iloc[0][kept] - 1
    _, chosen = fits(fell.drop(list(changed)), (price * now["Stocks"]).drop(list(changed)), price, now["Volume"], now["Market"].eq("KOSPI"))
    months = [day_of(day) for day in sessions if day > start]
    traded = pd.concat([day["Close"] * day["Volume"] for day in months if day["Volume"].notna().any()], axis=1).mean(axis=1).reindex(now.index)
    chosen = chosen.reindex(now.index, fill_value=False)
    table = pd.DataFrame({"종목": now["Name"], "시장": now["Market"].map(marcap.MARKETS), "12월 등락(%)": (100 * fell).round(1)})[chosen]
    return table.loc[traded[chosen].sort_values(ascending=False).index]


def main(argv: list[str]) -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    if argv[:1] == ["list"]:
        sessions = seen_before(dt.date.today())
        path = OUT / f"list_{sessions[-1]}.csv"
        if path.exists():  # the year-end is judged on this very list, so a second run must not replace it
            print(f"{sessions[-1]} 종가까지 본 명단은 이미 있어 다시 만들지 않습니다: {lake.rel(path)}")
            return 0
        table = coming(sessions)
        table.to_csv(path, encoding="utf-8-sig", lineterminator="\n")
        print(f"{sessions[-1]} 종가까지 본 명단 {len(table)}종목, 많이 거래된 순서: {lake.rel(path)}")
        return 0
    table = rounds()
    table.to_csv(OUT / "rounds.csv", index=False, float_format="%.6f", encoding="utf-8-sig", lineterminator="\n")
    print(table.drop(columns=["decided"]).round(1).to_string(index=False))
    after = table["list"] - 100 * COST
    print(f"\nafter {100 * COST:.1f}%: {after.mean():.1f}% a round, up in {(after > 0).sum()} of {len(after)}; ahead of all small shares in {(table['list'] > table['all_small']).sum()}. The rule was made on {MADE}: only later year-ends judge it")
    return 0
