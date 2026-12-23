"""Every backtest on naver-stock's long daily history, for the private screen and the lab page.

1. rules.py on the shares then in the KOSPI 200 and KOSDAQ 150, and on the 1,000 largest American ones, a flawed list
   (shares.py).
2. `reports`: a year's excess return after the clubs' buy reports by the share's RS on that day. The reports were chosen
   at the time, so this does not hang on today's list.
3. rotation.py. 4. index_trend.py.

Every result is computed at each slippage of backtest/costs.py. Nothing derived here but statistics may be published.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from verdict import lake
from verdict.backtest import costs
from verdict.backtest.trend import WEIGHTS, YEAR, strength
from verdict.market import index_trend, members
from verdict.market.ranks import rank_in
from verdict.market.rotation import DRAWS, LEFT_OUT, market_panel, report_panel, slot_tests
from verdict.market.rules import rules
from verdict.market.shares import LIQUID, STALE, Market, load
from verdict.prices.indices import load_kospi_total_return
from verdict.reports import event_study

POOLS = ("KOSPI200", "KOSDAQ150", "US")  # lists the rules choose from

# ── Reports ──────────────────────────────────────────────────────────────────

GROUPS = (("strong", "RS 80 이상", 80, 100), ("middle", "RS 50~79", 50, 80), ("weak", "RS 50 미만", 0, 50))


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
                       "beat": float(100 * (year > 0).mean()), **event_study.path_stats(paths[mask], names[mask], DAYS)})
    return {"days": DAYS, "groups": groups, "rho": rho, "p": p, "n": int(done.sum()),
            "start": str(table["report_date"].min())}


DAYS = list(range(0, event_study.HORIZON + 1, event_study.STEP))


def run() -> dict:
    markets = {market: load(market) for market in ("KR", "US")}  # KR: the scale the clubs' shares are rated on
    pools = {name: markets["US"] if name == "US" else members.load(name) for name in POOLS}
    kospi = load_kospi_total_return()
    tested = {name: slot_tests(*market_panel(m), m.close.index, m.bench, market_panel(m, breakout=True)[0])
              for name, m in pools.items()}
    tested["REPORTS"] = slot_tests(*report_panel(markets), kospi, report_panel(markets, breakout=True)[0])
    return {"costs": [{"friction": f, "buy": costs.case(f).buy, "sell": costs.case(f).sell} for f in costs.FRICTIONS],
            "rules": {name: rules(m) for name, m in pools.items()},
            "index_trend": {name: index_trend.backtest(name) for name in members.FUNDS}, "reports": reports(markets), "slots": tested,
            "draws": {"n": DRAWS, "left_out": LEFT_OUT}}
