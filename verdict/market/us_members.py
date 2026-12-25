"""The S&P 500 and the Nasdaq 100 as they were on each day since 2017, and daily bars for those who were in them.

The lists are others' work: data/silver/reference/us_index_members.json says whose and carries their licence. The private
database has bars of the thousand American shares that are large today, so a member that has shrunk since is missing there, and
one that changed its exchange lacks the years before; `fetch` asked Yahoo for those that still trade. A company that was taken
over or went bankrupt, or whose ticker belongs to another one now, stays without bars and out of every backtest
(docs/DATA-LAYERS.md counts them).

A member that changes its ticker after `until` needs its new one in the file: factory/panel.py names who has no bars.
"""
from __future__ import annotations

import datetime as dt
import functools
import json
import time

import pandas as pd

from verdict import lake
from verdict.files import replace_atomic
from verdict.market import naver
from verdict.prices import yahoo

FIRST = pd.Timestamp("2017-01-01")  # the bars begin in 2016, and a score looks a year back
BATCH, PAUSE = 10, 20               # symbols in one question, seconds before the next
PAYOUT = 0.1                        # of the price: more was paid for a merger (Dr Pepper in 2018, 84%) and is no dividend


@functools.cache
def reference() -> dict:
    return json.loads(lake.SILVER_US_MEMBERS.read_text(encoding="utf-8"))


def until() -> pd.Timestamp:
    """The last day the file speaks of; the private database's evening lists go on from there."""
    return pd.Timestamp(reference()["until"])


def lists(index: str) -> dict[pd.Timestamp, set[str]]:
    """The members on every day the list changed, under the tickers the companies have now."""
    stays = [(f"US_{now}", max(pd.Timestamp(start), FIRST), pd.Timestamp(end or pd.Timestamp.max)) for name, _, start, end, now in reference()["stays"] if name == index and now]
    days = sorted({day for _, start, end in stays for day in (start, end) if day <= until()})
    return {day: {share for share, start, end in stays if start <= day < end} for day in days}


def bars() -> pd.DataFrame:
    """naver.long_daily("US") with Yahoo's bars for the shares it lacks days of, adjusted alike: for splits, not for dividends."""
    ours, theirs = naver.long_daily("US").reset_index(), pd.read_parquet(lake.US_MEMBER_BARS)
    last = theirs.groupby("ticker")["date"].max()
    # A split since they were asked for shows as another close on the newest day both have.
    both = theirs.merge(ours[["date", "ticker", "close"]], on=["date", "ticker"], suffixes=("", "_ours")).sort_values("date").groupby("ticker").last()
    basis = theirs["ticker"].map(both["close_ours"] / both["close"]).fillna(1.0)
    prices = ["open", "high", "low", "close"]
    theirs = theirs.assign(volume=theirs["volume"] / basis, **{name: theirs[name] * basis for name in prices})
    rest = ours[~(ours["date"] <= ours["ticker"].map(last))]
    return pd.concat([rest, theirs[rest.columns]]).set_index(["date", "ticker"]).sort_index()


def without_payouts(answer: pd.DataFrame) -> pd.DataFrame:
    """One share's answer adjusted as Naver's bars are: a payment above PAYOUT counts as put back into the share at that day's
    close. A spin-off that Yahoo states as a split is in its prices already."""
    own = answer.dropna(subset=["Close"])
    large = (own["Dividends"] > PAYOUT * own["Close"].shift()) & (own["Stock Splits"] == 0)
    kept = (own["Close"] / (own["Close"] + own["Dividends"])).where(large, 1.0)
    before = kept[::-1].cumprod()[::-1].shift(-1, fill_value=1.0)
    return pd.DataFrame({name.lower(): own[name] * before for name in ("Open", "High", "Low", "Close")} | {"volume": own["Volume"]}).rename_axis("date")


def fetch() -> None:
    """Ask Yahoo, once and politely, for the shares the file names. The answer stays good: `bars` sees to later splits."""
    wanted, parts = reference()["yahoo"], []
    for at in range(0, len(wanted), BATCH):
        time.sleep(PAUSE if at else 0)
        batch = wanted[at:at + BATCH]
        answer = yahoo.daily(batch, dt.date(2015, 12, 1), until().date(), adjusted=False, actions=True)
        parts += [without_payouts(answer.xs(share, axis=1, level=1)).assign(ticker=share) for share in batch]
    found = pd.concat(parts).reset_index()
    replace_atomic(lake.US_MEMBER_BARS, lambda fh: found.to_parquet(fh.buffer, compression="zstd", index=False))


if __name__ == "__main__":
    fetch()
