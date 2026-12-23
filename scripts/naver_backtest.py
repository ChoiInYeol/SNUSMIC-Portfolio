"""Backtests on naver-stock's long daily history: RS and industry rules, and RS as a filter for club reports.

    uv run scripts/va.py naver --backtest    # run these, then show them on the private screen

Three kinds of test, because they can be trusted to different degrees.

1. `rules`: monthly portfolios of the shares then in the KOSPI 200 and in the KOSDAQ 150 (index_trend.py), shares
   since delisted included, and of the 1,000 largest US shares. The US list is today's, because no past share counts are held: every company that has since shrunk
   or been delisted is missing and every return is too high, a rule's gap to `equal` included. On Korea's 1,000
   largest shares the same shortcut turned the RS rule's -23% a year into +14% (2026-12-22).
2. `reports`: one-year excess return of the clubs' buy reports, split by the stock's RS on the report date.
   The reports were chosen at the time, so this one does not depend on today's list (only the ranking scale does).

3. `slots`: Minervini's trend template with RS of 70 or more, traded in a fixed number of slots that better
   shares may take over (backtest/slots.py). Run on the same three lists (the US one flawed as in 1) and on shares with a
   club buy report in the last 18 months (chosen at the time, in KRW, from 2020 like the published strategies).
   `breakout` is one more rule on the same lists, O'Neil's: buy only on the day a share passing the template with
   a weighted RS of 70 or more closes at a 50-session high on 1.5 times its average volume, cut every loss at 7%,
   sell on a close under the 50-day average, never swap. Its settings were fixed before its first run.

No look-ahead: scores and filters use closes up to the last session of a month; trades happen at the next open.
Parameters were fixed before the first run and nothing here is tuned. Returns are in local currency and
exclude dividends. Costs are those of backtest/costs.py, every result at each slippage assumption;
idle cash earns CASH_YIELD_DAILY. `slots` tries many settings at once, so its best row is partly luck.
Research only: the results are derived from Naver's data and stay in the git-ignored cache/naver.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, fields

import numpy as np
import pandas as pd

import event_study
import lake
import marcap
import naver_data as nd
from backtest import costs, slots
from backtest.config import CASH_YIELD_DAILY, SIM_START
from backtest.metrics import excess_sharpe
from backtest.trend import MONTH, REPORT_MONTHS, RS_FLOOR, WEIGHTS, YEAR, strength, template
from market_calendars import month_ended
from strategy_catalog import RS_RULES

INDEX_ETF = {"KR": "069500", "US": "SPY"}
POOLS = ("KOSPI200", "KOSDAQ150", "US")  # lists the rules choose from
INDEX_NAMES = {"KOSPI200": "코스피 200 TR", "KOSDAQ150": "코스닥 150 TR", "US": "SPY"}
FUNDS = {"069500", "229200", "SPY", "QQQ"}  # loaded to compare with, not to hold
LARGEST = 1000     # shares per market, as naver-stock loads them
LIQUID = 300       # eligible: the most traded shares of the last LIQUID_DAYS, as known that day
LIQUID_DAYS = 60
HELD = 20
FEWEST = 5         # shares an industry needs before its median means something
FEWEST_RATED = 100 # rated shares a market needs before its first decision
STALE = 5          # sessions without a trade after which a share is not bought


@dataclass(frozen=True)
class Market:
    """Dates by tickers, adjusted for splits."""
    name: str
    open: pd.DataFrame
    high: pd.DataFrame
    low: pd.DataFrame
    close: pd.DataFrame
    volume: pd.DataFrame
    index: pd.Series          # the index ETF's close
    industry: pd.Series       # today's classification
    size: pd.DataFrame | None = None  # rank by market value at each close; None where only today's list is known
    gone: pd.DataFrame | None = None  # delisted by that session; `open` then repeats the last close, to sell at
    total: pd.Series | None = None    # the index with dividends reinvested, to be measured against

    def among(self, frame: pd.DataFrame) -> pd.DataFrame:
        """Only the shares that were in the list on each day."""
        return frame if self.size is None else frame.where(self.size <= LARGEST)

    @property
    def bench(self) -> pd.Series:
        return self.index if self.total is None else self.total


def load(market: str) -> Market:
    bars = nd.long_daily(market)
    if market == "KR":
        return _korea(bars)
    import index_trend
    wide = {name: bars[name].unstack("ticker") for name in ("open", "high", "low", "close", "volume")}
    fund = INDEX_ETF[market]
    sessions = wide["close"][fund].dropna().index
    wide = {name: frame.reindex(sessions) for name, frame in wide.items()}
    index = wide["close"][fund]
    shares = [c for c in wide["close"].columns if c not in FUNDS]
    industry = nd.scores().loc[market]["industry"].replace("", np.nan).reindex(shares)
    return Market(market, *(wide[name][shares] for name in ("open", "high", "low", "close", "volume")), index, industry,
                  total=index_trend._yahoo(fund).reindex(sessions).ffill())


def _korea(bars: pd.DataFrame) -> Market:
    """Every share that was ever among the LARGEST: the archive to its last session, naver-stock's bars after it.

    naver-stock goes on loading a share that drops out of its list, so the days after the archive stay complete.
    """
    seam = pd.Timestamp(marcap.ARCHIVE_END)
    recent = {name: bars[name].unstack("ticker") for name in ("open", "high", "low", "close", "volume")}
    index = recent["close"][INDEX_ETF["KR"]].dropna()
    sessions = index.index
    held = pd.concat([marcap.year(y)[["Date", "Code", "Marcap"]] for y in range(sessions[0].year, seam.year + 1)])
    worth = held.pivot(index="Date", columns="Code", values="Marcap").astype(float)
    later = {day: listing for day in sessions[sessions > seam] if (listing := marcap.listing(day.date())) is not None}
    if later:
        worth = pd.concat([worth, pd.DataFrame({day: (x["Close"] * x["Stocks"]).astype(float) for day, x in later.items()}).T])
    worth = worth.reindex(sessions).ffill(limit=STALE)
    size = worth.rank(axis=1, ascending=False)
    codes = [code for code, best in size.min().items() if best <= LARGEST]
    wide = joined(codes, sessions, recent)
    opened, high, low = (wide[name].where(wide[name] > 0) for name in ("open", "high", "low"))
    listed = worth[codes].notna()
    gone = ~listed[::-1].cummax()[::-1]
    close = wide["close"]
    industry = nd.scores().loc["KR"]["industry"].replace("", np.nan).reindex(codes)
    return Market("KR", opened.where(~gone, close.ffill()), high, low, close, wide["volume"], index, industry, size[codes], gone)


def joined(codes: list[str], sessions: pd.DatetimeIndex, recent: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """Korean shares over `sessions`: the archive to its last day, naver-stock's bars after it, on one split basis."""
    seam = pd.Timestamp(marcap.ARCHIVE_END)
    held = marcap.panel(codes, sessions[0].date())
    old = {name: held[name].reindex(columns=codes) for name in recent}
    new = {name: frame.reindex(columns=codes).loc[seam:] for name, frame in recent.items()}
    traded = new["close"].notna()
    # Splits since the archive show as a different close on the day both have.
    basis = (new["close"].loc[seam] / old["close"].loc[seam]).fillna(1.0)
    out = {}
    for name in recent:
        before = old[name] / basis if name == "volume" else old[name] * basis
        out[name] = pd.concat([before, new[name].where(traded).loc[new[name].index > seam]]).reindex(sessions)
    return out


def percentile(power: pd.DataFrame) -> pd.DataFrame:
    """1 (weakest) to 99 (strongest) across each row, as analyze.py ranks."""
    below = power.rank(axis=1, method="min") - 1
    return (1 + (98 * below.div((power.notna().sum(axis=1) - 1).clip(lower=1), axis=0)).round()).where(power.notna())


# Weighted RS, as naver-stock's tools/analyze.py: the 3-, 6- and 12-month returns ranked 1-99 across the market,
# the ranks added 5:3:2 and ranked again. Weighting ranks rather than returns keeps the 12 months from outweighing.
RECENT = {63: 0.5, 126: 0.3, 252: 0.2}


def _everyone(frame: pd.DataFrame) -> pd.DataFrame:
    return frame


def blend(closes: pd.DataFrame, among: Callable[[pd.DataFrame], pd.DataFrame] = _everyone) -> pd.DataFrame:
    return sum(w * percentile(among(closes / closes.shift(n) - 1)) for n, w in RECENT.items())


def weighted(closes: pd.DataFrame, among: Callable[[pd.DataFrame], pd.DataFrame] = _everyone) -> pd.DataFrame:
    return percentile(blend(closes, among))


def place(known: np.ndarray, value: float) -> float:
    """Where a value would rank among sorted values, 1-99."""
    return 1 + round(98 * np.searchsorted(known, value) / max(len(known), 1))


@dataclass(frozen=True)
class Scale:
    """A market's sorted period returns and blends on each session, to give a share outside its list a weighted RS."""
    periods: dict[int, dict[pd.Timestamp, np.ndarray]]
    blends: dict[pd.Timestamp, np.ndarray]

    @classmethod
    def of(cls, closes: pd.DataFrame, among: Callable[[pd.DataFrame], pd.DataFrame] = _everyone) -> Scale:
        def sessions(frame: pd.DataFrame) -> dict[pd.Timestamp, np.ndarray]:
            return {day: np.sort(row[~np.isnan(row)]) for day, row in zip(frame.index, frame.to_numpy(), strict=True)
                    if np.count_nonzero(~np.isnan(row)) >= LIQUID}
        return cls({n: sessions(among(closes / closes.shift(n) - 1)) for n in RECENT}, sessions(blend(closes, among)))

    def rate(self, close: pd.Series) -> pd.Series:
        """The share's weighted RS on each of its sessions that the market rated; NaN before a year of prices."""
        moves = {n: (close / close.shift(n) - 1).to_numpy() for n in RECENT}
        out = np.full(len(close), np.nan)
        for at, day in enumerate(close.index):
            known = self.blends.get(day)
            values = [moves[n][at] for n in RECENT]
            if known is None or any(v != v for v in values):
                continue
            mixed = sum(w * place(self.periods[n][day], v) for (n, w), v in zip(RECENT.items(), values, strict=True))
            out[at] = place(known, mixed)
        return pd.Series(out, index=close.index)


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
RULES: dict[str, tuple[str, str, Callable[[Signals], list[str]]]] = {key: (*RS_RULES[key], pick) for key, pick in {
    "rs": lambda s: _top(s.rs),
    "trend": lambda s: _top(s.rs[(s.rs >= 80) & s.rising]) if s.market_up else [],
    "industry": _leaders,
    "high": lambda s: _top(s.rs[s.from_high >= -0.05]),
    "pullback": lambda s: _top(-s.month[s.rs >= 80]),
    "improving": lambda s: _top((s.rs - s.rs_before)[s.rs >= 50]),
    "weak": lambda s: _top(-s.rs),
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


def reports(markets: dict[str, Market]) -> dict:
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
    for market, m in markets.items():
        full = m.among(strength(m.close.ffill(limit=STALE)))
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


# ── Slots ────────────────────────────────────────────────────────────────────

CHEAP = costs.case(min(costs.FRICTIONS))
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


DAYS = list(range(0, event_study.HORIZON + 1, event_study.STEP))


def run() -> dict:
    import index_trend
    from backtest.warehouse import load_kospi_total_return
    markets = {market: load(market) for market in ("KR", "US")}  # KR: the scale the clubs' shares are rated on
    pools = {name: markets["US"] if name == "US" else index_trend.load(name) for name in POOLS}
    kospi = load_kospi_total_return()
    tested = {name: slot_tests(*market_panel(m), m.close.index, m.bench, market_panel(m, breakout=True)[0])
              for name, m in pools.items()}
    tested["REPORTS"] = slot_tests(*report_panel(markets), kospi, report_panel(markets, breakout=True)[0])
    return {"costs": [{"friction": f, "buy": costs.case(f).buy, "sell": costs.case(f).sell} for f in costs.FRICTIONS],
            "rules": {name: rules(m) for name, m in pools.items()},
            "index_trend": {name: index_trend.backtest(name) for name in index_trend.FUNDS}, "reports": reports(markets), "slots": tested,
            "draws": {"n": DRAWS, "left_out": LEFT_OUT}}
