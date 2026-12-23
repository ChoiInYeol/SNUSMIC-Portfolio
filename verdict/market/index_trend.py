"""Strong shares while the index trends up, a parked portfolio while it does not: KOSPI 200 and KOSDAQ 150.

On the last session of each month, for each index on its own:
- index above its 200-day average: hold the HELD strongest of the shares then in the index (RS ranked among those
  shares only) that have an RS of STRONG or more and trade above their own 50- and 200-day averages, equal weights;
- otherwise hold backtest/allweather.py, the usual all-weather mix of US funds.

Members are the lists of the time: quarter ends from KRX (naver-stock's release `index`, 2007 and 2015 onwards), then
the holdings of the fund that copies the index, which naver-stock stores every evening. Shares since delisted are
priced from the marcap archive and sold at their last close.

    now()      today's state and shares, from the nightly database alone -> data/gold/market/index_trend.json
               `dual` is strategies/kospi200-dual.toml decided on the same data, for portfolio/ideas.py to list
    backtest() the rule and what each half of it adds -> data/gold/market/tests.json (market/backtest.py runs it)

The backtest trades a change between shares and funds one session later than the live rule (decided at a close,
traded at the next close). Shares are held without dividends; the index and the funds have theirs reinvested, so the
comparison leans against the rule. All settings were fixed before the first run; `sweep` shows the ones around them.
"""
from __future__ import annotations

import functools
from dataclasses import dataclass

import numpy as np
import pandas as pd

from verdict.backtest import allweather, costs
from verdict.backtest.config import CASH_YIELD_DAILY
from verdict.market import backtest as nb, naver
from verdict.prices.calendars import month_end

FUNDS = {"KOSPI200": "069500", "KOSDAQ150": "229200"}  # hold every share of the index
AVERAGE = 200
HELD = 20
STRONG = 80
SWEEP = {"average": (100, 150, 200, 250), "held": (10, 15, 20, 30, 40), "strong": (0, STRONG), "daily": (False, True)}
CHART_YEARS = 3
DUAL = {"KOSPI200": "kospi200-dual"}  # the strategy file each list of portfolio/ideas.py follows
WAITING = 10


# ── Data ─────────────────────────────────────────────────────────────────────

def members(index: str) -> dict[pd.Timestamp, set[str]]:
    """The shares of the index on each day a list exists; each holds until the next."""
    old = naver._read("SELECT date, code FROM index_members WHERE index_name = ?", index, path=naver.INDEX)
    new = naver._read("SELECT date, code FROM index_members WHERE index_name = ? AND date > ?", index, old["date"].max())
    return {pd.Timestamp(day): set(codes) for day, codes in pd.concat([old, new]).groupby("date")["code"]}


def level(index: str) -> pd.Series:
    """The index's daily close, carried on with its fund's price once KRX's series ends."""
    own = naver._read("SELECT date, close FROM index_levels WHERE index_name = ?", index, path=naver.INDEX).set_index("date")["close"]
    fund = naver._read("SELECT date, close FROM bars_1d WHERE market = 'KR' AND code = ? ORDER BY date", FUNDS[index]).set_index("date")["close"]
    last = own.index.max()
    if last in fund.index:
        own = pd.concat([own, fund[fund.index > last] / fund[last] * own[last]])
    own.index = pd.to_datetime(own.index)
    return own.sort_index().astype(float)


def belongs(lists: dict[pd.Timestamp, set[str]], days: pd.DatetimeIndex, codes: pd.Index) -> pd.DataFrame:
    """1 while a share is in the index and infinite otherwise: the `size` a Market asks for."""
    size = pd.DataFrame(np.inf, index=days, columns=codes)
    starts = sorted(lists)
    for start, end in zip(starts, [*starts[1:], None]):
        during = (days >= start) & (days < end if end is not None else True)
        size.loc[during, [c for c in lists[start] if c in codes]] = 1.0
    return size


@functools.cache
def total(index: str) -> pd.Series:
    """The index with dividends reinvested: its level times what its fund has paid out."""
    fund = _yahoo(f"{FUNDS[index]}.KS")
    own = level(index)
    paid = (fund / own.reindex(fund.index)).dropna()
    return own * paid.reindex(own.index.union(paid.index)).ffill().bfill().reindex(own.index)


@functools.cache
def _yahoo(symbol: str) -> pd.Series:
    """Closes with dividends reinvested, downloaded whole: appended pieces would not share one basis."""
    import yfinance as yf

    from verdict.prices.store import record_raw_prices
    raw = yf.download(symbol, start="2006-01-01", auto_adjust=True, progress=False, threads=False)
    if raw.empty:
        raise RuntimeError(f"Yahoo returned nothing for {symbol}")
    record_raw_prices("yfinance", f"IDX_{symbol}", raw, library="yfinance", request={"ticker": symbol, "start": "2006-01-01", "adjusted": True})
    close = raw["Close"]
    close = (close.iloc[:, 0] if isinstance(close, pd.DataFrame) else close).dropna()
    close.index = pd.to_datetime(close.index).tz_localize(None)
    return close


@functools.cache
def load(index: str) -> nb.Market:
    """Every share that was ever in the index, from 2006."""
    lists = members(index)
    bars = naver.recent_daily("KR")
    recent = {name: bars[name].unstack("ticker") for name in ("open", "high", "low", "close", "volume")}
    own_level = level(index)
    days = own_level.index
    wide = nb.joined(sorted(set().union(*lists.values())), days, recent)
    opened, high, low = (wide[name].where(wide[name] > 0) for name in ("open", "high", "low"))
    close = wide["close"]
    ends = close.apply(pd.Series.last_valid_index)
    gone = pd.DataFrame({code: days > (end if end < days[-1 - nb.STALE] else days[-1]) for code, end in ends.items()}, index=days)
    return nb.Market(index, opened.where(~gone, close.ffill()), high, low, close, wide["volume"], own_level,
                     pd.Series(np.nan, index=close.columns), belongs(lists, days, close.columns), gone, total(index))


# ── Rule ─────────────────────────────────────────────────────────────────────

def rising(index: pd.Series, average: int = AVERAGE, daily: bool = False) -> pd.Series:
    """1.0 on the days the rule holds shares, decided at that close (the month's last one unless `daily`)."""
    above = (index > index.rolling(average).mean()).astype(float)
    if daily:
        return above
    ends = pd.Series(index.index, index=index.index).groupby(index.index.to_period("M")).last().iloc[:-1]
    return above.loc[ends].reindex(index.index).ffill().fillna(0.0)


def strongest(s: nb.Signals, held: int = HELD, strong: int = STRONG) -> list[str]:
    return nb._top(s.rs[(s.rs >= strong) & s.rising] if strong else s.rs, held)


def parked(days: pd.DatetimeIndex) -> pd.Series:
    """Daily KRW return of the all-weather mix, over all the years Yahoo has."""
    return allweather.returns(days, _yahoo, _won())


def _won() -> pd.Series:
    from verdict.backtest.warehouse import load_usdkrw
    return load_usdkrw().dropna()


def switch(shares: pd.Series, other: pd.Series, on: pd.Series) -> pd.Series:
    """Value of 1 that earns `shares` while on and `other` while off. Both are daily returns."""
    held = on.shift(2).reindex(shares.index).fillna(0.0)
    move = held.diff().fillna(held.iloc[0])
    cost = move.clip(lower=0) * costs.BASE.buy + (-move).clip(lower=0) * costs.BASE.sell + move.abs() * costs.BASE.park
    return (1 + held * shares + (1 - held) * other.reindex(shares.index) - cost).cumprod()


# ── Results ──────────────────────────────────────────────────────────────────

def beside(nav: pd.Series, index: pd.Series) -> dict:
    """Return, fall and the yearly gap to the index with its 95% interval (monthly log returns)."""
    monthly = pd.DataFrame({"nav": nav, "index": index}).dropna().resample("ME").last()
    gap = np.log(monthly).diff().dropna()
    gap = 1200 * (gap["nav"] - gap["index"])
    error = 1.97 * gap.std() / np.sqrt(len(gap))
    late = gap.iloc[len(gap) // 2:]
    s = nb.summarize(nav)
    out = {"cagr": s["cagr"], "mdd": s["mdd"], "sharpe": s["sharpe"], "gap": gap.mean(), "low": gap.mean() - error,
           "high": gap.mean() + error, "late_gap": late.mean()}
    return {key: float(value) for key, value in out.items()}


def backtest(index: str) -> dict:
    m = load(index)
    signals = nb.targets(m)
    first = m.close.index[m.close.index.get_loc(min(signals)) + 1]
    bench = m.total.loc[first:] / m.total.shift(1)[first]
    moves = bench.pct_change().fillna(bench.iloc[0] - 1)
    other = parked(m.close.index)

    @functools.cache
    def shares(held: int, strong: int) -> pd.Series:
        nav = nb.simulate(m, signals, lambda s: strongest(s, held, strong), held)[0]
        return nav.pct_change().fillna(nav.iloc[0] - 1)

    on = rising(m.index)
    picks = shares(HELD, STRONG)
    cash = pd.Series(CASH_YIELD_DAILY, index=m.close.index)
    navs = {"rule": switch(picks, other, on), "fund": switch(moves, other, on), "cash": switch(picks, cash, on),
            "always": (1 + picks).cumprod(), "parked": (1 + other.loc[first:]).cumprod(), "index": bench}
    sweep = [beside(switch(shares(held, strong), other, rising(m.index, average, daily)), bench)
             for average in SWEEP["average"] for held in SWEEP["held"] for strong in SWEEP["strong"] for daily in SWEEP["daily"]]
    monthly = pd.DataFrame({key: navs[key] for key in ("rule", "index", "parked")}).resample("ME").last()
    yearly = pd.concat([pd.DataFrame(1.0, index=[first - pd.Timedelta(days=366)], columns=monthly.columns), monthly]).resample("YE").last().pct_change().iloc[1:]
    held = on.shift(2).loc[first:].fillna(0.0)
    return {
        "start": str(first.date()), "end": str(m.close.index[-1].date()),
        "rows": [{"key": key, **beside(nav, bench)} for key, nav in navs.items()],
        "invested": 100 * float(held.mean()), "switches": int((held.diff().abs() > 0).sum()),
        "sweep": {"tried": len(sweep), "beat": sum(r["cagr"] > beside(bench, bench)["cagr"] for r in sweep), "sure": sum(r["low"] > 0 for r in sweep),
                  "median": float(np.median([r["cagr"] for r in sweep])), "median_mdd": float(np.median([r["mdd"] for r in sweep]))},
        "years": [{"year": int(day.year), **{key: 100 * float(row[key]) for key in yearly}} for day, row in yearly.iterrows()],
        "dates": [str(day.date()) for day in monthly.index.where(monthly.index <= m.close.index[-1], m.close.index[-1])],
        "on": [int(v) for v in held.resample("ME").last()],
        "curves": {key: [round(float(v), 4) for v in monthly[key]] for key in monthly},
    }


# ── Now ──────────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class Decision:
    day: pd.Timestamp
    up: bool
    shares: pd.DataFrame  # rs, strongest first


def decide(m: nb.Market) -> Decision:
    """What the last finished month's close decided."""
    signals = nb.targets(m, today=True)
    day = max(signals)
    picks = strongest(signals[day])
    average = m.index.rolling(AVERAGE).mean()
    return Decision(day, bool(m.index[day] > average[day]), signals[day].rs.loc[picks].to_frame("rs"))


def follow(m: nb.Market, index: str, names: pd.Series) -> dict:
    """The strategy file's standing decisions, going on from those portfolio/ideas.py has recorded."""
    from verdict.portfolio import idea_record
    from verdict.factory import live, spec
    plan = spec.load(DUAL[index]).plan()
    days, close = m.close.index, m.close.ffill(limit=nb.STALE)
    member = (m.size <= nb.LARGEST) & close.notna() & (m.volume.fillna(0).rolling(nb.STALE).sum() > 0)
    quotes = live.Quotes(days, [f"KR_{c}" for c in m.close.columns], {**{k: getattr(m, k).to_numpy(float) for k in ("open", "high", "low", "volume")},
                         "close": close.to_numpy(float), "index": m.index.to_numpy(float)[:, None]}, member.to_numpy())
    today = days[-1].date()
    parts = live.decisions(plan, today, quotes, idea_record.decided(idea_record.logs(), index, today.isoformat()), lambda day: pd.Timestamp(day) in days)
    ahead = live.decide(plan, quotes)
    shares = {s for p in parts for s in p["shares"]} | set(ahead.ranked[:WAITING])
    return {"as_of": today.isoformat(), "gap": round(ahead.gap, 1), "parts": parts, "waiting": list(ahead.ranked[:WAITING]),
            "names": {s: names.get(s.removeprefix("KR_")) or s.removeprefix("KR_") for s in sorted(shares)}}


def now() -> dict:
    bars = naver.recent_daily("KR")
    wide = {name: bars[name].unstack("ticker") for name in ("open", "high", "low", "close", "volume")}
    names = naver.scores().loc["KR"]["name"]
    out, dual = {}, {}
    for index in FUNDS:
        lists, own = members(index), level(index)
        days = wide["close"].index
        codes = [c for c in wide["close"].columns if any(c in lists[day] for day in sorted(lists)[-8:])]
        frames = {name: frame[codes] for name, frame in wide.items()}
        m = nb.Market(index, *(frames[name] for name in ("open", "high", "low", "close", "volume")), own.reindex(days).ffill(),
                      pd.Series(np.nan, index=codes), belongs(lists, days, pd.Index(codes)))
        if index in DUAL:
            dual[index] = follow(m, index, names)
        d = decide(m)
        gap = 100 * (own / own.rolling(AVERAGE).mean() - 1)
        weekly = gap[gap.index > gap.index[-1] - pd.DateOffset(years=CHART_YEARS)].resample("W-FRI").last().dropna()
        weekly.index = weekly.index.where(weekly.index <= own.index[-1], own.index[-1])
        out[index] = {
            "as_of": str(own.index[-1].date()), "decided": str(d.day.date()), "up": d.up, "next": str(month_end(own.index[-1].date())),
            "gap": round(float(gap.iloc[-1]), 1), "decided_gap": round(float(gap[d.day]), 1),
            "chart": {"dates": [str(day.date()) for day in weekly.index], "gap": [round(float(v), 1) for v in weekly]},
            "shares": [{"ticker": code, "name": names.get(code) or code, "rs": round(float(row["rs"]))} for code, row in d.shares.iterrows()],
        }
    return {"parked": allweather.WEIGHTS, "held": HELD, "indexes": out, "dual": dual}
