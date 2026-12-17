"""Backtests on naver-stock's long daily history: RS and industry rules, and RS as a filter for club reports.

    uv run scripts/va.py naver --backtest    # run these, then show them on the private screen

Two kinds of test, because they can be trusted to different degrees.

1. `rules`: monthly portfolios of the about 1,000 largest shares per market. The list is today's, so every
   company that has since shrunk or been delisted is missing and every absolute return is too high. `equal`
   holds the whole eligible list and carries the same flaw, so only the gap to `equal` says something about a
   rule, and even that gap is flattered: past winners that later collapsed are gone.
2. `reports`: one-year excess return of the clubs' buy reports, split by the stock's RS on the report date.
   The reports were chosen at the time, so this one does not depend on today's list (only the ranking scale does).

No look-ahead: scores and filters use closes up to the last session of a month; trades happen at the next open.
Parameters were fixed before the first run and nothing here is tuned. Returns are in local currency and
exclude dividends. Selling costs SELL_COST and buying nothing (the published engines charge
COST_PER_SIDE both ways); idle cash earns CASH_YIELD_DAILY as it does there.
Research only: the results are derived from Naver's data and stay in the git-ignored cache/naver.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import numpy as np
import pandas as pd

import event_study
import lake
import naver_data as nd
from backtest.config import CASH_YIELD_DAILY
from backtest.metrics import excess_sharpe

INDEX_ETF = {"KR": "069500", "US": "SPY"}
FUNDS = {"069500", "229200", "SPY", "QQQ"}  # loaded to compare with, not to hold
WEIGHTS = {63: 0.4, 126: 0.2, 189: 0.2, 252: 0.2}  # the same score as naver-stock's tools/analyze.py
MONTH, YEAR = 21, 252
LIQUID = 300       # eligible: the most traded shares of the last LIQUID_DAYS, as known that day
LIQUID_DAYS = 60
HELD = 20
SELL_COST = 0.002  # 20bp of what is sold
FEWEST = 5         # shares an industry needs before its median means something
STALE = 5          # sessions without a trade after which a share is not bought


@dataclass(frozen=True)
class Market:
    """Dates by tickers, adjusted for splits."""
    name: str
    open: pd.DataFrame
    high: pd.DataFrame
    close: pd.DataFrame
    volume: pd.DataFrame
    index: pd.Series          # the index ETF's close
    industry: pd.Series       # today's classification


def load(market: str) -> Market:
    bars = nd.long_daily(market)
    wide = {name: bars[name].unstack("ticker") for name in ("open", "high", "close", "volume")}
    fund = INDEX_ETF[market]
    sessions = wide["close"][fund].dropna().index
    wide = {name: frame.reindex(sessions) for name, frame in wide.items()}
    index = wide["close"][fund]
    shares = [c for c in wide["close"].columns if c not in FUNDS]
    industry = nd.scores().loc[market]["industry"].replace("", np.nan).reindex(shares)
    return Market(market, *(wide[name][shares] for name in ("open", "high", "close", "volume")), index, industry)


def strength(closes: pd.DataFrame) -> pd.DataFrame:
    return 100 * sum(w * (closes / closes.shift(n) - 1) for n, w in WEIGHTS.items())


def percentile(power: pd.DataFrame) -> pd.DataFrame:
    """1 (weakest) to 99 (strongest) across each row, as analyze.py ranks."""
    below = power.rank(axis=1, method="min") - 1
    return (1 + (98 * below.div((power.notna().sum(axis=1) - 1).clip(lower=1), axis=0)).round()).where(power.notna())


# ── Rules ────────────────────────────────────────────────────────────────────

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


def _top(values: pd.Series, count: int = HELD) -> list[str]:
    return list(values.dropna().sort_values(ascending=False, kind="stable").index[:count])


def _leaders(s: Signals) -> list[str]:
    ranked = pd.DataFrame({"rs": s.rs, "before": s.rs_before, "industry": s.industry}).dropna()
    groups = ranked.groupby("industry").agg(rs=("rs", "median"), before=("before", "median"), n=("rs", "size"))
    leading = groups[(groups["n"] >= FEWEST) & (groups["rs"] >= 50) & (groups["rs"] >= groups["before"])]
    return [share for name in _top(leading["rs"], 4) for share in _top(ranked.loc[ranked["industry"] == name, "rs"], 5)]


# key: (name, what it holds, rule). Each holds equal weights of at most HELD shares; empty places stay cash.
RULES: dict[str, tuple[str, str, Callable[[Signals], list[str]]]] = {
    "rs": ("RS 상위", "RS가 가장 높은 20종목", lambda s: _top(s.rs)),
    "trend": ("RS + 추세", "RS 80 이상, 50일·200일선 위. 지수가 200일선 아래면 현금",
              lambda s: _top(s.rs[(s.rs >= 80) & s.rising]) if s.market_up else []),
    "industry": ("주도 업종", "주도 업종 4곳에서 RS 상위 5종목씩", _leaders),
    "high": ("신고가 근처", "1년 고점에서 5% 이내인 종목 중 RS 상위 20", lambda s: _top(s.rs[s.from_high >= -0.05])),
    "pullback": ("강한 종목의 눌림", "RS 80 이상 중 한 달 수익률이 가장 낮은 20", lambda s: _top(-s.month[s.rs >= 80])),
    "improving": ("RS 급상승", "RS 50 이상 중 한 달 새 RS가 가장 많이 오른 20",
                  lambda s: _top((s.rs - s.rs_before)[s.rs >= 50])),
    "weak": ("RS 하위", "비교용. RS가 가장 낮은 20종목", lambda s: _top(-s.rs)),
    "equal": ("전체 균등", "비교 기준. 살 수 있는 300종목을 모두 같은 비중으로", lambda s: list(s.rs.dropna().index)),
}


def targets(m: Market, every: int | None = None) -> dict[pd.Timestamp, Signals]:
    """Signals at each decision close: month ends, or every `every` sessions."""
    close = m.close.ffill(limit=STALE)
    rs = percentile(strength(close))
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
        decisions = list(month_ends.iloc[:-1])
    else:
        decisions = list(days[YEAR + MONTH::every])
    rs_before = rs.shift(MONTH)
    out = {}
    for day in decisions:
        score = rs.loc[day].where(traded.loc[day])
        score = score[score.notna()]
        if len(score) < LIQUID or day == days[-1]:
            continue
        pick = value.loc[day].reindex(score.index).nlargest(LIQUID).index
        before = rs_before.loc[day]
        out[day] = Signals(score[pick], before[pick], month.loc[day, pick], from_high.loc[day, pick],
                           rising.loc[day, pick], m.industry.reindex(pick), bool(up[day]))
    return out


def simulate(m: Market, signals: dict[pd.Timestamp, Signals], rule: Callable[[Signals], list[str]],
             held: int = HELD) -> tuple[pd.Series, float]:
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
                left = worth - SELL_COST * np.maximum(now - goal * left, 0).sum()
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


def rules(market: str) -> dict:
    m = load(market)
    signals = targets(m)
    navs, turns = {}, {}
    for key, (_, _, rule) in RULES.items():
        navs[key], turns[key] = simulate(m, signals, rule, LIQUID if key == "equal" else HELD)
    base = navs["equal"]
    index = m.index.reindex(base.index)
    # Bought at the same first open would need the ETF's open; its previous close is within a day of it.
    index = index / m.index.shift(1)[base.index[0]]
    rows = [{"key": key, "name": name, "rule": text, "turnover": turns[key], **summarize(navs[key], base)}
            for key, (name, text, _) in RULES.items()]
    rows.append({"key": "index", "name": {"KR": "KODEX 200", "US": "SPY"}[market], "rule": "지수 ETF를 사서 보유(배당 제외)",
                 "turnover": 0.0, **summarize(index, base)})
    grid = []
    for every, label in ((5, "매주"), (None, "매달"), (63, "분기마다")):
        chosen = signals if every is None else targets(m, every)
        for held in (10, 20, 40):
            nav, turn = simulate(m, chosen, lambda s, n=held: _top(s.rs, n), held)
            grid.append({"every": label, "held": held, "turnover": turn, **summarize(nav)})
    curves = pd.DataFrame({**navs, "index": index}).resample("W-FRI").last().dropna(how="all")
    return {
        "market": market, "start": str(base.index[0].date()), "end": str(base.index[-1].date()),
        "shares": int(m.close.shape[1]), "rows": rows, "grid": grid,
        "dates": [str(d.date()) for d in curves.index],
        "curves": {key: [round(float(v), 4) for v in curves[key]] for key in curves},
    }


# ── Reports ──────────────────────────────────────────────────────────────────

GROUPS = (("strong", "RS 80 이상", 80, 100), ("middle", "RS 50~79", 50, 80), ("weak", "RS 50 미만", 0, 50))


def rank_in(strengths: pd.Series, value: float) -> float:
    """Where a share outside the list would rank in it."""
    known = np.sort(strengths.dropna().to_numpy())
    return 1 + round(98 * np.searchsorted(known, value) / max(len(known), 1))


def reports() -> dict:
    """One-year excess return after the clubs' buy reports, by RS on the last close before publication."""
    table = pd.read_csv(lake.GOLD_REPORT_PERFORMANCE, encoding="utf-8-sig", dtype={"ticker": str})
    table = table[table["rating_class"] != "sell"].dropna(subset=["report_date", "ticker"])
    table = table.drop_duplicates(["market", "ticker", "report_date"])

    def closes(name: str) -> pd.Series | None:
        path = lake.SILVER_PRICES / f"{name}.csv"
        if not path.exists():
            return None
        return pd.read_csv(path, index_col=0, parse_dates=True)["close"].astype(float).dropna().sort_index()

    index = {name: closes(f"IDX_{name}") for name in ("KOSPI", "KOSDAQ", "US")}
    power = {}
    for market in ("KR", "US"):
        full = strength(load(market).close.ffill(limit=STALE))
        power[market] = full[full.notna().sum(axis=1) >= LIQUID]
    rows = []
    for row in table.itertuples():
        published = pd.Timestamp(row.report_date)
        ranks = power[row.market]
        known = ranks.index[ranks.index < published]
        stock = closes(f"{row.market}_{row.ticker}")
        if not len(known) or stock is None:
            continue
        past = stock[stock.index < published]
        if len(past) <= YEAR:
            continue
        own = 100 * sum(w * (past.iloc[-1] / past.iloc[-1 - n] - 1) for n, w in WEIGHTS.items())
        bench = index["US"] if row.market == "US" else index["KOSDAQ" if row.exchange == "KOSDAQ" else "KOSPI"]
        path = event_study.excess_path(stock, bench, published)
        if path is not None:
            rows.append((f"{row.market}_{row.ticker}", rank_in(ranks.loc[known[-1]], own), path))
    names = np.array([r[0] for r in rows])
    rs = np.array([r[1] for r in rows])
    paths = np.vstack([r[2] for r in rows])
    done = ~np.isnan(paths[:, -1])
    rho, p = event_study.spearman(rs[done], paths[done, -1])
    groups = []
    for key, label, low, high in GROUPS:
        mask = (rs >= low) & (rs < high)
        year = paths[mask & done, -1]
        groups.append({"key": key, "label": label, "tickers": int(len(set(names[mask & done]))),
                       "beat": float(100 * (year > 0).mean()), **event_study._series(paths[mask], names[mask], DAYS)})
    return {"days": DAYS, "groups": groups, "rho": rho, "p": p, "n": int(done.sum()),
            "start": str(table["report_date"].min())}


DAYS = list(range(0, event_study.HORIZON + 1, event_study.STEP))


def run() -> dict:
    return {"rules": {market: rules(market) for market in ("KR", "US")}, "reports": reports()}
