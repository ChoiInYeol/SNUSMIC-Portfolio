"""Monthly portfolios picked by relative strength and industry, against all liquid shares held equally and the index.

Scores and filters use closes up to the last session of a month and trades happen at the next open. Settings were fixed
before the first run and nothing here is tuned. Returns are in local currency without dividends; idle cash earns
CASH_YIELD_DAILY. On Korea's 1,000 largest shares of today, instead of each day's, the RS rule's -23% a year read +14%.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
import pandas as pd

from verdict.backtest import costs
from verdict.backtest.config import CASH_YIELD_DAILY
from verdict.backtest.metrics import excess_sharpe
from verdict.backtest.trend import MONTH, YEAR, strength
from verdict.market.ranks import percentile
from verdict.market.shares import FEWEST, FEWEST_RATED, LIQUID, LIQUID_DAYS, STALE, Market
from verdict.prices.calendars import month_ended
from verdict.site.catalog import RS_RULES

INDEX_NAMES = {"KOSPI200": "코스피 200 TR", "KOSDAQ150": "코스닥 150 TR", "US": "SPY"}
HELD = 20
CHEAP = costs.case(min(costs.FRICTIONS))


@dataclass(frozen=True)
class Signals:
    """Everything a rule may look at, one row per share, as of one close."""
    rs: pd.Series
    rs_before: pd.Series
    month: pd.Series          # return over MONTH sessions
    from_high: pd.Series      # close / highest high of the year - 1
    rising: pd.Series         # above both the 50- and the 200-day average
    industry: pd.Series
    market_up: bool           # the index ETF is above its 200-day average


def top(values: pd.Series, count: int = HELD) -> list[str]:
    return list(values.dropna().sort_values(ascending=False, kind="stable").index[:count])


def _leaders(s: Signals) -> list[str]:
    ranked = pd.DataFrame({"rs": s.rs, "before": s.rs_before, "industry": s.industry}).dropna()
    groups = ranked.groupby("industry").agg(rs=("rs", "median"), before=("before", "median"), n=("rs", "size"))
    leading = groups[(groups["n"] >= FEWEST) & (groups["rs"] >= 50) & (groups["rs"] >= groups["before"])]
    return [share for name in top(leading["rs"], 4) for share in top(ranked.loc[ranked["industry"] == name, "rs"], 5)]


# key: (name, what it holds, rule). Each holds equal weights of at most HELD shares; empty places stay cash.
RULES: dict[str, tuple[str, str, Callable[[Signals], list[str]]]] = {key: (*RS_RULES[key], pick) for key, pick in {
    "rs": lambda s: top(s.rs),
    "trend": lambda s: top(s.rs[(s.rs >= 80) & s.rising]) if s.market_up else [],
    "industry": _leaders,
    "high": lambda s: top(s.rs[s.from_high >= -0.05]),
    "pullback": lambda s: top(-s.month[s.rs >= 80]),
    "improving": lambda s: top((s.rs - s.rs_before)[s.rs >= 50]),
    "weak": lambda s: top(-s.rs),
    "equal": lambda s: list(s.rs.dropna().index),
}.items()}


def targets(m: Market, every: int | None = None, today: bool = False) -> dict[pd.Timestamp, Signals]:
    """Signals at each decision close: month ends, or every `every` sessions. `today` takes the last day too when the calendar
    says it ends the month; a backtest leaves it out, having no session after it to trade in."""
    close = m.close.ffill(limit=STALE)
    rs = percentile(m.among(strength(close)))
    value = (m.close * m.volume).fillna(0).rolling(LIQUID_DAYS).median()
    traded = m.volume.fillna(0).rolling(STALE).sum() > 0
    month = close / close.shift(MONTH) - 1
    from_high = close / m.high.rolling(YEAR, min_periods=YEAR // 2).max() - 1
    rising = (close > close.rolling(50).mean()) & (close > close.rolling(200).mean())
    up = m.index > m.index.rolling(200).mean()
    days = m.close.index
    if every is None:
        month_ends = pd.Series(days, index=days).groupby(days.to_period("M")).last()
        # The newest month is not over; its last session so far is not a month end.
        over = today and month_ended(days[-1].date()) == days[-1].date()
        decisions = list(month_ends if over else month_ends.iloc[:-1])
    else:
        decisions = list(days[YEAR + MONTH::every])
    rs_before = rs.shift(MONTH)
    out = {}
    for day in decisions:
        score = rs.loc[day].where(traded.loc[day])
        score = score[score.notna()]
        if len(score) < FEWEST_RATED or (day == days[-1] and not today):
            continue
        pick = value.loc[day].reindex(score.index).nlargest(LIQUID).index
        before = rs_before.loc[day]
        out[day] = Signals(score[pick], before[pick], month.loc[day, pick], from_high.loc[day, pick],
                           rising.loc[day, pick], m.industry.reindex(pick), bool(up[day]))
    return out


def simulate(m: Market, signals: dict[pd.Timestamp, Signals], rule: Callable[[Signals], list[str]],
             held: int = HELD, cost: costs.Costs = costs.BASE) -> tuple[pd.Series, float]:
    """Daily value of 1 invested at the first trade, and the yearly one-way turnover."""
    days = m.close.index
    close = m.close.ffill().to_numpy()
    opened = m.open.to_numpy()
    column = {c: i for i, c in enumerate(m.close.columns)}
    trades = {days.get_loc(day) + 1: rule(s) for day, s in signals.items()}
    first = min(trades)
    shares, cash, turnover = np.zeros(close.shape[1]), 1.0, 0.0
    values = []
    for at in range(first, len(days)):
        cash *= 1 + CASH_YIELD_DAILY
        if at in trades:
            price = np.nan_to_num(opened[at])  # 0: not trading today, so what is held of it stays
            worth = cash + shares @ price
            picks = [column[c] for c in trades[at] if price[column[c]] > 0]
            goal = np.zeros_like(shares)
            if picks:
                goal[picks] = 1 / max(held, len(picks))
            # Costs come out of the portfolio, so solve for the value left after paying them.
            now = shares * price
            left = worth
            for _ in range(20):
                change = goal * left - now
                left = worth - cost.buy * np.maximum(change, 0).sum() - cost.sell * np.maximum(-change, 0).sum()
            moved = np.abs(goal * left - now).sum()
            turnover += moved / 2 / worth if worth > 0 else 0.0
            shares = np.divide(goal * left, price, out=shares.copy(), where=price > 0)
            cash = left - goal.sum() * left
        values.append(cash + shares @ np.nan_to_num(close[at]))
    nav = pd.Series(values, index=days[first:])
    return nav, turnover / (len(nav) / YEAR)


def summarize(nav: pd.Series, base: pd.Series | None = None) -> dict:
    nav = pd.concat([pd.Series([1.0], index=[nav.index[0] - pd.Timedelta(days=1)]), nav])
    years = (nav.index[-1] - nav.index[0]).days / 365.25
    out = {"cagr": 100 * (nav.iloc[-1] ** (1 / years) - 1), "mdd": 100 * (nav / nav.cummax() - 1).min(),
           "sharpe": excess_sharpe(nav)}
    if base is not None:
        yearly = pd.DataFrame({"nav": nav, "base": base}).dropna().resample("YE").last()
        gain = yearly.pct_change()
        gain.iloc[0] = yearly.iloc[0] - 1
        out["years"] = {str(day.year): 100 * row["nav"] for day, row in gain.iterrows()}
        out["beat"] = [int((gain["nav"] > gain["base"]).sum()), len(gain)]
        # Mean monthly gap to `equal`, with its t-statistic.
        gap = pd.DataFrame({"nav": nav, "base": base}).dropna().resample("ME").last().pct_change().dropna()
        gap = gap["nav"] - gap["base"]
        spread = gap.std()
        out["gap_month"] = 100 * gap.mean()
        out["t"] = float(gap.mean() / (spread / np.sqrt(len(gap)))) if spread > 1e-12 else None
    return out


def rules(m: Market) -> dict:
    market = m.name
    signals = targets(m)
    # Only shares still listed have an industry, so choosing by it would bring today's list back in.
    known = {key: rule for key, rule in RULES.items() if m.size is None or key != "industry"}
    navs, turns = {}, {}
    for key, (_, _, rule) in known.items():
        navs[key], turns[key] = simulate(m, signals, rule, 1 if key == "equal" else HELD)
    base = navs["equal"]
    index = m.bench.reindex(base.index)
    # Bought at the same first open would need the ETF's open; its previous close is within a day of it.
    index = index / m.bench.shift(1)[base.index[0]]
    cheap = {key: simulate(m, signals, rule, 1 if key == "equal" else HELD, CHEAP)[0]
             for key, (_, _, rule) in known.items()}
    rows = [{"key": key, "name": name, "rule": text, "turnover": turns[key], **summarize(navs[key], base),
             "cheap_cagr": summarize(cheap[key])["cagr"]} for key, (name, text, _) in known.items()]
    rows.append({"key": "index", "name": INDEX_NAMES.get(market, market), "rule": "지수 매수 후 보유, 분배금 재투자",
                 "turnover": 0.0, **summarize(index, base)})
    rows[-1]["cheap_cagr"] = rows[-1]["cagr"]
    grid = []
    for every, label in ((5, "매주"), (None, "매달"), (63, "분기마다")):
        chosen = signals if every is None else targets(m, every)
        for held in (10, 20, 40):
            nav, turn = simulate(m, chosen, lambda s, n=held: top(s.rs, n), held)
            grid.append({"every": label, "held": held, "turnover": turn, **summarize(nav)})
    curves = pd.DataFrame({**navs, "index": index}).resample("W-FRI").last().dropna(how="all")
    return {
        "market": market, "start": str(base.index[0].date()), "end": str(base.index[-1].date()),
        "shares": int(m.close.shape[1]), "rows": rows, "grid": grid,
        "dates": [str(d.date()) for d in curves.index],
        "curves": {key: [round(float(v), 4) for v in curves[key]] for key in curves},
    }
