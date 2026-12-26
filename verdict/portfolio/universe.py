"""Shares that need prices though no report names them: the ones a strategy chose, its funds and the members of the indexes."""
from __future__ import annotations

import datetime as dt
from dataclasses import replace

import numpy as np
import pandas as pd

from verdict.backtest import allweather
from verdict.factory import history, live, panel
from verdict.factory.followed import FOLLOWED
from verdict.market import members, naver
from verdict.portfolio.idea_record import decided, logs
from verdict.prices.clock import closed_bar_end

FUNDS = {("US", fund) for fund in {*allweather.WEIGHTS, *allweather.SMALLER.values()}}
STRONGEST = 150  # a decision looks at the first 30 at most, on closes a session newer than the private ones these are found on: of 895 since 2018 one would have missed a share


def chosen_shares() -> set[tuple[str, str]]:
    """Every share a strategy has listed, for its record goes on though a report's ticker is corrected later, and those behind what it
    held when it was published."""
    return {(share["market"], share["ticker"]) for one in FOLLOWED for record in logs(one) for share in record["shares"]} | \
        {(share[:2], share[3:]) for one in FOLLOWED for part in history.past(one)["parts"] for share in part["shares"]}


def american_until() -> str:
    """The last American session the private database knows, "" without it."""
    return naver.read("SELECT max(date) FROM bars_1d WHERE market = 'US'").iloc[0, 0] if members.known() else ""


def listed_names() -> dict[str, str]:
    """What the index lists call their shares: a handful is in no other file."""
    rows = naver.read("SELECT index_name, code, name FROM index_members WHERE name <> '' ORDER BY date") if members.known() else pd.DataFrame(columns=["index_name", "code", "name"])
    return {f"{members.INDEXES[index]}_{naver.ticker(code)}": name for index, code, name in rows.itertuples(index=False)}


def index_members(today: dt.date) -> set[tuple[str, str]]:
    """The index members a decision on `today` may pick from; none without the private database, which names them.

    All Korean ones. Of the American ones no report names 448, and Yahoo, asked share by share, shuts out a computer that
    asks too much. So these are the STRONGEST by each strategy's own score on Naver's prices, on the last close and on every
    deciding day a part of the money still waits for, and the few that have not been traded for a year in Naver's lists.
    Whether they pass its other conditions is not asked: a share that does not on the last private close may on the next."""
    if not members.known():
        return set()
    lists, bars = members.on(today), naver.recent_daily("US")
    american, known = sorted(lists["SP500"] | lists["NASDAQ100"]), bars["close"].groupby(level="ticker").count()
    quotes, wanted = _quotes(bars, american, pd.Timestamp(today)), {share for share in american if known.get(share[3:], 0) <= 252}
    for one in FOLLOWED:
        settled, closed = decided(logs(one), today.isoformat()), closed_bar_end(one.markets[0], today)
        for day in {today, *(day for after in one.plan.after if (day := live.period_ended(one.plan, closed, after)).isoformat() != settled.get(after, {}).get("day"))}:
            wanted |= set(live.decide(replace(one.plan, filters=()), quotes.until(day)).ranked[:STRONGEST])
    return {(share[:2], share[3:]) for share in wanted | lists["KOSPI200"] | lists["KOSDAQ150"]}


def _quotes(bars: pd.DataFrame, shares: list[str], day: pd.Timestamp) -> live.Quotes:
    """Naver's closes of these American shares: all that the scores ask for."""
    days = live.levels()[bars.index.levels[0][0]:day].index
    close = bars["close"].unstack("ticker").reindex(columns=[share[3:] for share in shares])
    close = close.reindex(days.union(close.index)).ffill(limit=5).loc[days].to_numpy(np.float64)
    return live.Quotes(days, shares, {"close": close}, np.isfinite(close), close, close, np.zeros(close.shape, bool), panel.sessions(days, shares))
