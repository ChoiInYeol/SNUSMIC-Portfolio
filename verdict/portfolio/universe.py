"""Shares that need prices though no report names them: the ones the strategy chose, its funds and the members of the indexes."""
from __future__ import annotations

import datetime as dt
import json

import numpy as np
import pandas as pd

from verdict import lake
from verdict.backtest import allweather
from verdict.factory import live, panel, spec
from verdict.market import members, naver
from verdict.portfolio.idea_record import LIST, decided, logs
from verdict.prices.calendars import month_ended

FUNDS = {("US", fund) for fund in {*allweather.WEIGHTS, *allweather.SMALLER.values()}}
STRONGEST = 60  # a decision looks at the first 30; the prices it is made on order the shares a little differently


def chosen_shares() -> set[tuple[str, str]]:
    """Every share the strategy has listed: its record goes on though a report's ticker is corrected later."""
    return {(row["market"], row["ticker"]) for path in lake.GOLD_IDEAS_LOG.glob("*.json") for row in json.loads(path.read_text(encoding="utf-8"))["lists"].get(LIST, [])}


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
    asks too much. So these are the STRONGEST by the strategy's own formulas on Naver's prices, on the last close and on every
    deciding day a part of the money still waits for, and the few that have not been traded for a year in Naver's lists."""
    if not members.known():
        return set()
    lists, plan, bars = members.on(today), spec.load(live.FOLLOWED).plan(), naver.recent_daily("US")
    american, known = sorted(lists["SP500"] | lists["NASDAQ100"]), bars["close"].groupby(level="ticker").count()
    quotes, wanted = _quotes(bars, american, pd.Timestamp(today)), {share for share in american if known.get(share[3:], 0) <= 252}
    settled = decided(logs(), today.isoformat())
    for day in {today, *(day for after in plan.after if (day := month_ended(today, after)).isoformat() != settled.get(after, {}).get("day"))}:
        wanted |= set(live.decide(plan, quotes.until(day)).ahead[:STRONGEST])
    return {(share[:2], share[3:]) for share in wanted | lists["KOSPI200"] | lists["KOSDAQ150"]}


def _quotes(bars: pd.DataFrame, shares: list[str], day: pd.Timestamp) -> live.Quotes:
    """Naver's bars of these American shares, as far as the strategy's formulas ask for them."""
    home = live.levels()[bars.index.levels[0][0]:day]
    close, high = (bars[name].unstack("ticker").reindex(columns=[share[3:] for share in shares]) for name in ("close", "high"))
    close = close.reindex(home.index.union(close.index)).ffill(limit=5).loc[home.index]
    fields = {"close": close.to_numpy(np.float64), "high": high.reindex(home.index).fillna(close).to_numpy(np.float64)}
    shape = close.shape
    fields |= {"home": np.repeat(home[["US"]].to_numpy(), shape[1], axis=1), "in_index": np.ones(shape, bool), "report_age": np.full(shape, np.nan)}
    return live.Quotes(home.index, shares, fields, np.isfinite(fields["close"]), fields["close"], fields["close"], np.zeros(shape, bool), panel.sessions(home.index, shares))
