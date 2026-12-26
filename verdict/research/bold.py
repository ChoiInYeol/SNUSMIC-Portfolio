"""Bold options to choose from: what made big money in 2020-2023 and again since 2024, the chance to reach a sum with each, and what each would hold now.

    uv run va research bold --start 5000 --save 3600 --goal 100000 --years 6   # in 10,000 won, `save` a year: growth, falls and the odds of every option
    uv run va research bold today --money 5000                                 # what each option holds now and how much of it to buy

The strongest shares: of the members of the S&P 500 and the Nasdaq 100 of that day, the few whose mean gain over 3, 6, 9 and 12 months is highest. Looked at
every fifth session, bought at the next open in equal parts, kept while among the first 2 x N. Every start day of the five is counted, so no lucky
one is picked. The chip fund moves twice as much as American chip makers each day. Beside them stand the two strategies that the site follows, as its
pages show them; one is this rule with three shares, decided at the end of each week. All was made on 2026-12-26 with these years in view: only
later days judge it (docs/ALPHA-FACTORY.md).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json

import numpy as np
import pandas as pd
from numba import njit

from verdict import lake
from verdict.site.catalog import STRATEGIES

OUT, KEPT = lake.RESEARCH_CACHE / "out" / "bold", lake.RESEARCH_CACHE / "bold"  # tables; prices asked from Yahoo
SPANS, LOOK = (63, 126, 189, 252), 5                              # sessions the gain is taken over; sessions between two looks
COST, IDLE = 0.002, 0.025                                         # of what is bought or sold, with the exchange of won; interest a year on money not in use
TAX, FREE = 0.22, 250                                             # of a year's gain abroad above so many 만 원
FROM, MIDDLE, LAST = "2019-12-31", "2023-12-31", "2026-11-30"     # the two stretches; the odds draw months from both
FUNDS = ["QQQ", "USD"]                                            # the Nasdaq 100; twice the American chip makers
SWING = 0.5                                                       # a year; the part of the money in the fund is this over its swing of 40 sessions
RUN, PATHS, SEED = 3, 20_000, 20261226                            # months drawn in a row; lives
LEADS = {"지난 7년처럼": 1.0, "앞선 폭 절반": 0.5, "나스닥만큼": 0.0}   # of the lead over the Nasdaq 100; the swings stay as they were


# ── What an option did ──────────────────────────────────────────────────────

@njit(cache=True)
def account(open_, low, close, order, count, room, stop, every, first, begin):
    """One won in the first `count` shares of `order` (rows: sessions, best first, -1 for none), set to equal parts at each look. A share is kept while among
    the first `room`. stop: sold at so much below its price of purchase, or at the open when that is lower; bought again at the next look if still first."""
    days = len(close)
    worth, held, units, paid, last, cash = np.ones(days), np.full(count, -1), np.zeros(count), np.zeros(count), np.zeros(count), 1.0
    for t in range(first + 1, days):
        if t - 1 - first >= begin and (t - 1 - first - begin) % every == 0:
            for k in range(count):
                if held[k] >= 0 and not (order[t - 1, :room] == held[k]).any():
                    price = open_[t, held[k]]
                    cash, held[k] = cash + units[k] * (price if np.isfinite(price) else last[k]) * (1 - COST), -1
            total = cash
            for k in range(count):
                if held[k] >= 0:
                    price = open_[t, held[k]]
                    last[k] = price if np.isfinite(price) else last[k]
                    total += units[k] * last[k]
            for k in range(count):
                if held[k] >= 0 and np.isfinite(open_[t, held[k]]):
                    more = total / count / last[k] - units[k]
                    cash, units[k] = cash - more * last[k] - abs(more) * last[k] * COST, units[k] + more
            for share in order[t - 1, :room]:
                empty = np.flatnonzero(held < 0)
                if share < 0 or len(empty) == 0:
                    break
                if (held == share).any() or not np.isfinite(open_[t, share]):
                    continue
                k, money = empty[0], min(total / count, cash / (1 + COST))
                held[k], units[k], paid[k], last[k], cash = share, money / open_[t, share], open_[t, share], open_[t, share], cash - money * (1 + COST)
        for k in range(count):
            if held[k] < 0:
                continue
            level = paid[k] * (1 - stop)
            if stop > 0 and low[t, held[k]] <= level:
                price = min(level, open_[t, held[k]])
                cash, held[k] = cash + units[k] * price * (1 - COST), -1
            elif np.isfinite(close[t, held[k]]):
                last[k] = close[t, held[k]]
        worth[t] = cash + (units * last)[held >= 0].sum()
    return worth


def gain(close: np.ndarray) -> np.ndarray:
    """The mean gain over SPANS, known at each close."""
    back = [np.vstack([np.full((span, close.shape[1]), np.nan), close[span:] / close[:-span] - 1]) for span in SPANS]
    return np.mean(back, axis=0)


def best(score: np.ndarray, keep: int) -> np.ndarray:
    """The columns with the highest scores of each row, best first; -1 where there are fewer."""
    filled = np.where(np.isfinite(score), -score, np.inf)
    order = np.argsort(filled, axis=1, kind="stable")[:, :keep]
    return np.where(np.isfinite(np.take_along_axis(filled, order, 1)), order, -1)


def lines(bars: dict[str, pd.DataFrame], inside: np.ndarray, won: pd.Series | float, count: int, stop: float = 0.0, first: str = "2018-01-02") -> pd.DataFrame:
    """The account in won, one column for each start day."""
    close = bars["close"].to_numpy(float)
    order, start = best(np.where(inside & np.isfinite(close), gain(close), np.nan), 2 * count), int(bars["close"].index.searchsorted(pd.Timestamp(first)))
    found = {begin: account(bars["open"].to_numpy(float), bars["low"].to_numpy(float), close, order, count, 2 * count, stop, LOOK, start, begin) for begin in range(LOOK)}
    return pd.DataFrame(found, bars["close"].index).mul(won, axis=0)[bars["close"].index[start]:]


def american() -> tuple[dict[str, pd.DataFrame], np.ndarray, pd.Series]:
    """Daily bars in dollars of all who were in the two lists since 2017, who was in them on each day, and won for a dollar."""
    from verdict.factory import panel
    pool = panel.load("POOL")
    ours = np.array([share.startswith("US_") for share in pool.shares])
    days, names = pd.DatetimeIndex(pool.days), [share[3:] for share in np.array(pool.shares)[ours]]
    since = days.searchsorted(pd.Timestamp("2017-01-01"))
    bars = {name: pd.DataFrame(np.asarray(pool.fields[name])[since:, ours], days[since:], names) for name in ("open", "low", "close")}
    with np.errstate(all="ignore"):
        won = pd.DataFrame(np.asarray(pool.trade_close)[since:, ours] / bars["close"].to_numpy(), days[since:]).median(axis=1).ffill().bfill()
    return bars, np.asarray(pool.fields["in_index"])[since:, ours] > 0, won


def funds() -> dict[str, pd.DataFrame]:
    """Daily bars in won of FUNDS, dividends counted; asked once a day."""
    from verdict.prices import yahoo
    today, path = dt.date.today(), KEPT / "funds.parquet"
    if not path.exists() or dt.date.fromtimestamp(path.stat().st_mtime) < today:
        KEPT.mkdir(parents=True, exist_ok=True)
        yahoo.daily([*FUNDS, "KRW=X"], dt.date(2015, 1, 1), today, adjusted=True)[["Open", "Close"]].stack(future_stack=True).to_parquet(path)
    raw = pd.read_parquet(path).unstack()
    days = raw["Close"]["QQQ"].dropna().index
    won = raw["Close"]["KRW=X"].ffill().reindex(days)
    return {name.lower(): raw[name][FUNDS].reindex(days).mul(won, axis=0) for name in ("Open", "Close")}


def part(close: pd.Series) -> pd.Series:
    """How much of the money may be in a fund for its swing to stay at SWING a year."""
    return (SWING / (np.log(close).diff().rolling(40).std() * 252 ** 0.5)).clip(upper=1)


def steady(close: pd.Series, open_: pd.Series) -> pd.Series:
    """One won with that part in the fund; decided at a close, traded at the next open, the rest earns IDLE."""
    night, day = (open_ / close.shift(1) - 1).fillna(0), (close / open_ - 1).fillna(0)
    old, new = part(close).shift(2).fillna(0), part(close).shift(1).fillna(0)
    return ((1 + old * night + (1 - old) * IDLE / 252) * (1 - COST / 2 * (new - old).abs()) * (1 + new * day)).cumprod()


def followed() -> dict[str, pd.DataFrame]:
    """The strategies of the site as its pages show them, from 100 on the evening before 2020 began."""
    kept = json.loads(lake.GOLD_NAV.read_text(encoding="utf-8"))
    days = pd.DatetimeIndex([FROM, *kept["dates"][1:]])
    return {STRATEGIES[key]: pd.DataFrame({key: values}, days) for key, values in kept["strategies"].items()}


def options() -> dict[str, tuple[pd.DataFrame, bool]]:
    """Every option's account in won, a column for each start day, and whether its gain is taxed only at the end."""
    bars, inside, won = american()
    fund = funds()
    return {
        "나스닥 100 보유": (fund["close"][["QQQ"]], True),
        **{name: (line, False) for name, line in followed().items()},
        **{f"미국 상승률 상위 {count}종목": (lines(bars, inside, won, count), False) for count in (5, 2)},
        "미국 상승률 상위 4종목, -8%에 손절": (lines(bars, inside, won, 4, stop=0.08), False),
        "반도체 2배 ETF 보유": (fund["close"][["USD"]], True),
        "반도체 2배 ETF, 출렁임만큼 줄여서": (steady(fund["close"]["USD"], fund["open"]["USD"]).to_frame(), False),
    }


# ── The odds ────────────────────────────────────────────────────────────────

def months(line: pd.DataFrame) -> np.ndarray:
    """Logarithm of each month's growth, start days x months."""
    ends = line[:LAST].resample("ME").last()
    return np.log(ends).diff()[pd.Timestamp(FROM) + pd.Timedelta(days=1):].to_numpy().T


def yearly(line: pd.DataFrame, a: str, b: str) -> float:
    """% a year between the last closes up to two days; the middle of the start days."""
    x = line[:b]
    grown = x.iloc[-1] / line[:a].iloc[-1]
    return float(100 * (grown.median() ** (365.25 / (x.index[-1] - pd.Timestamp(a)).days) - 1))


def fall(line: pd.DataFrame) -> float:
    x = line[FROM:]
    return float(100 * (x / x.cummax() - 1).min().median())


def lives(log_growth: np.ndarray, start: float, save: float, goal: float, years: int, late: bool, seed: int) -> dict[str, float]:
    """Months drawn in runs of RUN from the option's own past, any start day. save: a year, paid in monthly. late: taxed when all is sold, not each year."""
    lot, (ways, past), span = np.random.default_rng(seed), log_growth.shape, 12 * years
    runs = -(-span // RUN)
    month = ((lot.integers(0, past, (PATHS, runs))[:, :, None] + np.arange(RUN)) % past).reshape(PATHS, -1)[:, :span]
    grow = np.exp(log_growth[np.repeat(lot.integers(0, ways, (PATHS, runs)), RUN, axis=1)[:, :span], month])
    worth, paid, before, reached = np.full(PATHS, float(start)), float(start), np.full(PATHS, float(start)), np.zeros(PATHS, bool)
    for t in range(span):
        worth, paid = (worth + save / 12) * grow[:, t], paid + save / 12
        owed = TAX * np.maximum(worth - (paid if late else before + save / 12 * (t % 12 + 1)) - FREE, 0)
        after = worth - owed
        reached |= after >= goal
        if not late and t % 12 == 11:
            worth = before = after
    return {"reached": 100 * reached.mean(), "middle": float(np.median(after)), "unlucky": float(np.quantile(after, 0.1)), "below_paid": 100 * float((after < paid).mean())}


def table(start: float, save: float, goal: float, years: int) -> pd.DataFrame:
    found = options()
    index, rows = months(found["나스닥 100 보유"][0]).mean(), []
    for name, (line, late) in found.items():
        own = months(line)
        row = {"방법": name, "2020~2023년 연 %": yearly(line, FROM, MIDDLE), "2024년부터 연 %": yearly(line, MIDDLE, str(line.index[-1].date())), "가장 깊은 낙폭 %": fall(line)}
        for lead, kept in LEADS.items():
            told = lives(own - (1 - kept) * (own.mean() - index), start, save, goal, years, late, SEED)
            row |= {f"{lead}: 목표에 닿을 확률 %": told["reached"], f"{lead}: 가운데": told["middle"], f"{lead}: 운 나쁜 열째": told["unlucky"], f"{lead}: 넣은 돈보다 적을 확률 %": told["below_paid"]}
        rows.append(row)
    return pd.DataFrame(rows).set_index("방법")


# ── Today ───────────────────────────────────────────────────────────────────

def ranking() -> pd.DataFrame:
    """The strongest members after the last close, by mean gain; asks Yahoo for the thirty that led on the pool's last day."""
    from verdict.prices import yahoo
    bars, inside, _ = american()
    near = best(np.where(inside & np.isfinite(bars["close"]), gain(bars["close"].to_numpy(float)), np.nan), 30)[-1]
    names, today = [bars["close"].columns[k] for k in near if k >= 0], dt.date.today()
    close = yahoo.daily(names, today - dt.timedelta(days=420), today, adjusted=True)["Close"].dropna(how="all").ffill(limit=2)
    found = pd.DataFrame({"gain": gain(close.to_numpy(float))[-1], "close": close.iloc[-1]}).sort_values("gain", ascending=False)
    found.attrs["day"] = close.index[-1].date()
    return found


def now(money: float) -> str:
    first, chips = ranking(), funds()["close"]["USD"]
    told = [f"{first.attrs['day']} 종가까지 보고, {money:,.0f}만 원을 넣을 때\n"]
    for count in (5, 3, 2):
        told.append(f"미국 상승률 상위 {count}종목: " + ", ".join(f"{name} {money / count:,.0f}만 원" for name in first.index[:count]) + f"\n  이미 들고 있다면 {2 * count}등 안에 있는 동안 둔다: {', '.join(first.index[:2 * count])}")
    told.append(f"반도체 2배 ETF(USD), 출렁임만큼 줄여서: {100 * part(chips).iloc[-1]:.0f}%, {money * part(chips).iloc[-1]:,.0f}만 원")
    told.append("\n닷새에 한 번(거래일로) 다시 본다. 순위는 3·6·9·12개월 수익률의 평균이다.\n" + first.head(10).assign(gain=100 * first["gain"], stop=0.92 * first["close"]).rename(columns={"gain": "평균 수익률 %", "close": "종가 달러", "stop": "8% 아래"}).round(2).to_string())
    return "\n".join(told)


def main(argv: list[str]) -> int:
    ask = argparse.ArgumentParser(prog="va research bold", description="Sums in 10,000 won (만 원); save: a year.")
    ask.add_argument("what", nargs="?", choices=["odds", "today"], default="odds")
    for name, usual in (("start", 5000.0), ("save", 3600.0), ("goal", 100000.0), ("money", 5000.0)):
        ask.add_argument(f"--{name}", type=float, default=usual)
    ask.add_argument("--years", type=int, default=6)
    asked = ask.parse_args(argv)
    OUT.mkdir(parents=True, exist_ok=True)
    if asked.what == "today":
        print(now(asked.money))
        return 0
    found = table(asked.start, asked.save, asked.goal, asked.years)
    path = OUT / "odds.csv"
    found.to_csv(path, float_format="%.4f", encoding="utf-8-sig", lineterminator="\n")
    print(found.round(0).astype(int).T.to_string())
    return 0
