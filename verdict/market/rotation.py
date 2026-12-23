"""Minervini's trend template in a fixed number of slots that stronger shares may take over (backtest/slots.py).

Run on the index lists and on shares with a club buy report in the last REPORT_MONTHS (in won, from 2020 like the
published strategies). `breakout` is O'Neil's rule on the same lists: buy a share passing the template on the day it
closes at a 50-session high on 1.5 times its usual volume, cut every loss at 7%, sell under the 50-day average, never swap.
Many settings are tried at once, so the best row is partly luck; `shaken` shows how much.
"""
from __future__ import annotations

from dataclasses import fields

import numpy as np
import pandas as pd

from verdict import lake
from verdict.backtest import costs, slots
from verdict.backtest.config import SIM_START
from verdict.backtest.trend import REPORT_MONTHS, RS_FLOOR, YEAR, strength, template
from verdict.market.ranks import Scale, percentile, weighted
from verdict.market.rules import CHEAP, summarize
from verdict.market.shares import FEWEST_RATED, LIQUID, LIQUID_DAYS, STALE, Market

TREND = 50    # a close below this average ends the trend
# How far slots may pile up on one share: label -> (spread, cap)
PILES = {"한 종목 한 칸": (1.0, 1), "힘에 비례": (1.0, None), "힘의 제곱": (0.5, None), "한 종목 집중": (0.0, None)}
MARGINS = {"교체 안 함": None, "50% 강하면": 0.5, "25% 강하면": 0.25, "조금이라도": 0.0}
SLOTS = (5, 10, 20)
DRAWS, LEFT_OUT, SEED = 20, 0.1, 7  # reruns without a random tenth of the shares: how much of a result is luck
BREAKOUT_DAYS = 50      # a close above every close of the sessions before
BREAKOUT_VOLUME = 1.5   # on this many times their average volume
BREAKOUT = slots.Policy(10, None, 1.0, 1, stop=0.07)  # O'Neil: one slot each, no swaps, cut every loss at 7%
SLOT_ROWS = (("한 종목 한 칸", "교체 안 함"), ("한 종목 한 칸", "25% 강하면"), ("힘에 비례", "25% 강하면"),
             ("힘의 제곱", "25% 강하면"), ("한 종목 집중", "25% 강하면"))


def breaks_out(close: pd.DataFrame, volume: pd.DataFrame) -> pd.DataFrame:
    before = close.shift(1).rolling(BREAKOUT_DAYS)
    return (close > before.max()) & (volume >= BREAKOUT_VOLUME * volume.shift(1).rolling(BREAKOUT_DAYS).mean())


def market_panel(m: Market, floor: int = RS_FLOOR, trend: int = TREND, breakout: bool = False) -> tuple[slots.Panel, int]:
    """`breakout`: the breakout rule's entries, ranked by weighted RS. Otherwise the slot rules', ranked by strength."""
    close = m.close.ffill(limit=STALE)
    power = strength(close)
    rs = percentile(m.among(power))
    value = (m.close * m.volume).fillna(0).rolling(LIQUID_DAYS).median()
    liquid = value.where(rs.notna()).rank(axis=1, ascending=False) <= LIQUID
    traded = m.volume.fillna(0).rolling(STALE).sum() > 0
    if breakout:
        power = weighted(close, m.among)
        buyable = template(close, m.high, m.low) & (power >= floor) & liquid & traded & breaks_out(close, m.volume)
    else:
        buyable = template(close, m.high, m.low) & (rs >= floor) & liquid & traded
    # Without prices for STALE sessions nothing is known to have broken; the share waits until it trades.
    intact = (close > close.rolling(trend).mean()) | (close.isna() if m.gone is None else close.isna() & ~m.gone)
    panel = slots.Panel(m.open.where(m.open > 0).to_numpy(), m.close.ffill().to_numpy(), power.to_numpy(),
                        buyable.to_numpy(), intact.to_numpy())
    return panel, int(np.argmax((rs.notna().sum(axis=1) >= FEWEST_RATED).to_numpy())) + 1


def report_panel(markets: dict[str, Market], floor: int = RS_FLOOR, trend: int = TREND,
                 breakout: bool = False) -> tuple[slots.Panel, int, pd.DatetimeIndex]:
    """Shares with a club buy report in the last REPORT_MONTHS, in KRW, on the union of both calendars."""
    table = pd.read_csv(lake.GOLD_REPORT_PERFORMANCE, encoding="utf-8-sig", dtype={"ticker": str})
    table = table[table["rating_class"] == "buy"].dropna(subset=["report_date", "ticker"])
    ranks = {}
    for market, m in markets.items():
        full = m.among(strength(m.close.ffill(limit=STALE)))
        ranks[market] = {day: np.sort(row[~np.isnan(row)]) for day, row in zip(full.index, full.to_numpy(), strict=True)}
    scales = {market: Scale.of(m.close.ffill(limit=STALE), m.among) for market, m in markets.items()} if breakout else {}
    days = pd.DatetimeIndex(sorted(set(markets["KR"].close.index) | set(markets["US"].close.index)))
    dollar = pd.read_csv(lake.SILVER_PRICES / "IDX_USDKRW.csv", index_col=0, parse_dates=True)["close"].sort_index()
    dollar = dollar.reindex(dollar.index.union(days)).ffill().reindex(days)
    columns: dict[str, list[pd.Series]] = {name: [] for name in ("open", "close", "strength", "buyable", "intact")}
    for (market, ticker), group in table.groupby(["market", "ticker"]):
        path = lake.SILVER_PRICES / f"{market}_{ticker}.csv"
        if not path.exists():
            continue
        own = pd.read_csv(path, index_col=0, parse_dates=True).sort_index()
        own = own[~own.index.duplicated(keep="last") & (own["close"] > 0)].loc[: days[-1]]
        if len(own) <= YEAR:
            continue
        close = own["close"].astype(float)
        power = strength(close.to_frame())["close"]
        rank = pd.Series([1 + 98 * np.searchsorted(known, v) / len(known) if v == v and (known := ranks[market].get(d)) is not None
                          and len(known) >= LIQUID else np.nan for d, v in power.items()], index=power.index)
        if breakout:
            power = rank = scales[market].rate(close)
            volume = own["volume"].astype(float).to_frame("close")
            entry = breaks_out(close.to_frame(), volume)["close"]
        else:
            entry = pd.Series(True, index=close.index)
        covered = pd.Series(False, index=close.index)
        for published in pd.to_datetime(group["report_date"]):
            covered |= (close.index >= published) & (close.index <= published + pd.DateOffset(months=REPORT_MONTHS))
        fits = template(close.to_frame(), own["high"].to_frame("close"), own["low"].to_frame("close"))["close"]
        rate = dollar if market == "US" else pd.Series(1.0, index=days)
        opened = own["open"].astype(float).where(own["open"] > 0).reindex(days) * rate.shift(1)
        mark = close.reindex(days).ffill() * rate
        # Quotes that stopped for a month are a delisting: sell at the last close, as the other engines do.
        last = pd.Series(close.index, index=close.index).reindex(days).ffill()
        gone = (days.to_series() - last).dt.days > 30
        opened = opened.where(~gone, mark.shift(1))
        recent = (days.to_series() - last).dt.days <= 7
        for name, series in (("open", opened), ("close", mark), ("strength", power.reindex(days).ffill().where(recent)),
                             ("buyable", (covered & fits & entry & (rank >= floor)).astype(float).reindex(days).ffill().eq(1) & recent),
                             ("intact", (close > close.rolling(trend).mean()).astype(float).reindex(days).ffill().ne(0) & ~gone)):
            columns[name].append(series)
    frames = {name: np.column_stack([c.to_numpy(dtype=bool if name in ("buyable", "intact") else float) for c in parts])
              for name, parts in columns.items()}
    return slots.Panel(**frames), int(days.searchsorted(pd.Timestamp(SIM_START))), days


def slot_tests(panel: slots.Panel, first: int, days: pd.DatetimeIndex, index: pd.Series, breakout: slots.Panel) -> dict:
    """The main rows at both costs with weekly curves, every combination at the base cost, and the breakout rule."""
    half = days[first + (len(days) - first) // 2]

    def nav(result: dict) -> pd.Series:
        return pd.Series(result["values"], index=days[first:])

    def halves(series: pd.Series) -> list[float]:
        late = series[series.index >= half]
        return [summarize(series[series.index < half])["cagr"], summarize(late / series[series.index < half].iloc[-1])["cagr"]]

    def shaken(on: slots.Panel, policy: slots.Policy) -> np.ndarray:
        rng = np.random.default_rng(SEED)  # the same draws for every policy, so they can be compared pairwise
        out = []
        for _ in range(DRAWS):
            kept = np.sort(rng.permutation(on.close.shape[1])[int(LEFT_OUT * on.close.shape[1]):])
            part = slots.Panel(*(getattr(on, f.name)[:, kept] for f in fields(slots.Panel)))
            out.append(summarize(nav(slots.run(part, policy, costs.BASE, first)))["cagr"])
        return np.array(out)

    curves: dict[str, pd.Series] = {}
    plain: list[np.ndarray] = []  # the draws of the first row: one slot per share, never swapped

    def row(on: slots.Panel, policy: slots.Policy, key: str, pile: str, margin: str) -> dict:
        result = slots.run(on, policy, costs.BASE, first)
        series = nav(result)
        curves[key] = series
        draws = shaken(on, policy)
        plain.append(draws)
        return {"shaken": [float(v) for v in np.percentile(draws, [10, 50, 90])], "wins": int((draws > plain[0]).sum()), "key": key, "pile": pile, "margin": margin, **summarize(series), "halves": halves(series),
                "cheap_cagr": summarize(nav(slots.run(on, policy, CHEAP, first)))["cagr"],
                **{k: result[k] for k in ("turnover", "trades", "names", "largest", "largest_ever", "invested")}}

    rows = []
    for pile, margin in SLOT_ROWS:
        spread, cap = PILES[pile]
        rows.append(row(panel, slots.Policy(10, MARGINS[margin], spread, cap), f"{pile}/{margin}", pile, margin))
    rule = row(breakout, BREAKOUT, "breakout", "한 종목 한 칸", "교체 안 함")
    bench = index.reindex(index.index.union(days)).ffill().reindex(days)
    curves["index"] = bench.iloc[first:] / bench.iloc[first - 1]
    grid = [{"slots": n, "pile": pile, "margin": margin, "turnover": (r := slots.run(panel, slots.Policy(n, gap, spread, cap), costs.BASE, first))["turnover"],
             "halves": halves(nav(r)), **summarize(nav(r))}
            for n in SLOTS for pile, (spread, cap) in PILES.items() for margin, gap in MARGINS.items()]
    weekly = pd.DataFrame(curves).resample("W-FRI").last().dropna(how="all")
    return {"start": str(days[first].date()), "end": str(days[-1].date()), "half": str(half.date()), "rows": rows, "grid": grid, "breakout": rule,
            "index": {**summarize(curves["index"]), "halves": halves(curves["index"])},
            "dates": [str(d.date()) for d in weekly.index],
            "curves": {key: [round(float(v), 4) for v in weekly[key]] for key in weekly}}
