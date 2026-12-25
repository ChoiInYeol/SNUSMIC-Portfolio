"""One fund for each sector (site/catalog.py SECTOR_FUNDS): its prices brought up to date, and where it stands among the others.

    uv run python -m verdict.market.sector_funds

Closes come from Yahoo with distributions reinvested and stay in the price lake as IDX_{code}.csv; what is published is computed
from them, and the last close. The order says what has risen, not what will: buying its first few every month trailed the index
in Japan, Europe and America (docs/ALPHA-FACTORY.md), so no rule trades on it.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from verdict import lake
from verdict.backtest.trend import MONTH, YEAR, strength
from verdict.files import replace_atomic
from verdict.market.ranks import place
from verdict.prices.indices import fetch_yahoo_index
from verdict.site.catalog import SECTOR_FUNDS

SUFFIX = {"KR": ".KS", "US": ""}  # what Yahoo puts behind the code
LATE = 5        # sessions a fund may lack at the end and still stand at its last close
COMPLETE = 0.8  # publish a market only when at least this part of its funds can be ranked
RETURNS = {"return_1m": MONTH, "return_3m": 63, "return_12m": YEAR}


def closes(market: str) -> pd.DataFrame:
    """Daily closes, a column for each fund. One that Yahoo has nothing for is named and left out."""
    found = {}
    for ticker in SECTOR_FUNDS[market]:
        try:
            found[ticker] = fetch_yahoo_index(ticker + SUFFIX[market], ticker)
        except Exception as exc:  # noqa: BLE001 - one fund renamed or closed is no reason to lose the rest
            print(f"::warning::sector fund {market} {ticker} left out: {exc}")
    return pd.DataFrame(found).sort_index()


def ranking(close: pd.DataFrame, shares: list[float]) -> dict:
    """The funds with a year of prices, strongest first, on the last session that half of them have. `rs` is where a fund
    would stand among the market's shares, whose strengths `shares` holds; both are measured alike."""
    day = close.index[close.notna().mean(axis=1) >= 0.5][-1]
    close = close.loc[:day].ffill(limit=LATE)
    power, known = strength(close), np.array(shares)
    now, before = power.iloc[-1].dropna().sort_values(ascending=False, kind="stable"), power.iloc[-1 - MONTH].rank(ascending=False, method="first")
    rows = [{
        "ticker": ticker, "rank": at, "rank_month_ago": None if np.isnan(before[ticker]) else int(before[ticker]), "rs": int(place(known, value)),
        **{name: round(100 * (close[ticker].iloc[-1] / close[ticker].iloc[-1 - n] - 1), 1) for name, n in RETURNS.items()},
        "close": round(float(close[ticker].iloc[-1]), 2),
    } for at, (ticker, value) in enumerate(now.items(), 1)]
    return {"as_of": f"{day:%Y-%m-%d}", "funds": rows}


def main() -> int:
    path = lake.GOLD_SECTOR_FUNDS
    published = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    shares, out = json.loads(lake.GOLD_MARKET_STRENGTHS.read_text(encoding="utf-8"))["strengths"], {}
    for market, listed in SECTOR_FUNDS.items():
        close = closes(market)
        found = ranking(close, shares[market]) if len(close) > YEAR else {"funds": []}
        if len(found["funds"]) < COMPLETE * len(listed):
            print(f"::warning::sector funds {market}: only {len(found['funds'])} of {len(listed)} can be ranked, the last ranking stands")
            found = published[market]
        out[market] = found
        print(f"sector funds {market}: {len(found['funds'])} ranked on the close of {found['as_of']}")
    replace_atomic(path, lambda fh: json.dump(out, fh, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
