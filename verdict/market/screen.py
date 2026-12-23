"""`va screen`: the private data on one local page (cache/naver/screen.html), never published: the model book with its
30-minute bars, every rank and industry, the last tests, and what the strategies' fills would have cost after the open.
"""
from __future__ import annotations

import argparse
import json
import webbrowser
from pathlib import Path

import pandas as pd

from verdict import lake
from verdict.market import naver


def holdings(book: dict) -> pd.DataFrame:
    """RS and industry trend of the model book's positions, heaviest first."""
    held = pd.DataFrame(book["positions"])[["market", "ticker", "name", "weight_pct"]]
    rated = held.join(naver.scores()[["industry", "rs", "rs_month_ago"]], on=["market", "ticker"])
    trend = naver.industries()[["stage", "rs"]].rename(columns={"rs": "industry_rs"})
    return rated.join(trend, on=["market", "industry"]).sort_values("weight_pct", ascending=False, ignore_index=True)


def fill_costs(trades: pd.DataFrame, window: int = 30) -> pd.DataFrame:
    """What trading over the first `window` minutes would have cost against the opening trade, in %.

    `trades` has market, ticker, date (YYYY-MM-DD) and side (buy/sell). Positive is worse than the open. The
    average weights each bar's (high + low + close) / 3 by its volume. Trades without bars that day are left out.
    """
    rows = []
    for (market, symbol), group in trades.groupby(["market", "ticker"]):
        bars = naver.minutes(market, symbol)
        days = pd.Index(bars.index.strftime("%Y-%m-%d"))
        for trade in group.itertuples():
            opened = pd.Timedelta(naver.session(market, trade.date)[0] + ":00")
            day = bars[days == trade.date]
            first = day[day.index - day.index.normalize() < opened + pd.Timedelta(minutes=window)]
            if first.empty or not first["volume"].sum() > 0:
                continue
            price = first[["high", "low", "close"]].mean(axis=1)
            average = (price * first["volume"]).sum() / first["volume"].sum()
            change = 100 * (average / first["open"].iloc[0] - 1)
            rows.append({"market": market, "ticker": symbol, "date": trade.date, "side": trade.side,
                         "open": first["open"].iloc[0], "average": average,
                         "cost_pct": change if trade.side == "buy" else -change})
    return pd.DataFrame(rows, columns=["market", "ticker", "date", "side", "open", "average", "cost_pct"])


def strategy_trades() -> pd.DataFrame:
    """Every buy and sell of the published strategies, once each."""
    parts = []
    for path in sorted(lake.GOLD_STRATEGY_TRADES.glob("*.csv")):
        ledger = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
        for column, side in (("매수일", "buy"), ("매도일", "sell")):
            parts.append(ledger[["시장", "티커", column]].set_axis(["market", "ticker", "date"], axis=1).assign(side=side))
    return pd.concat(parts).dropna().drop_duplicates(ignore_index=True)


def screen(book: dict) -> Path:
    """Write the private page: holdings with 30-minute bars, industries, RS ranking and the last backtest."""
    held = json.loads(holdings(book).to_json(orient="records", force_ascii=False))
    returns = {(p["market"], p["ticker"]): p["return_pct"] for p in book["positions"]}
    for row in held:
        row["return_pct"] = returns[row["market"], row["ticker"]]
        bars = naver.minutes(row["market"], row["ticker"], 30)
        row["bars"] = None if bars.empty else {
            "time": list(bars.index.strftime("%Y-%m-%d %H:%M")), "close": bars["close"].round(4).tolist()}
    ranked = naver.scores().reset_index().drop(columns=["code"]).sort_values("rs", ascending=False)
    data = {
        "book": {"strategy": book["strategy"], "as_of": book["as_of"]},
        "holdings": held,
        "industries": json.loads(naver.industries().reset_index().to_json(orient="records", force_ascii=False)),
        "scores": json.loads(ranked.to_json(orient="records", force_ascii=False)),
        "backtest": json.loads(lake.GOLD_MARKET_TESTS.read_text(encoding="utf-8")) if lake.GOLD_MARKET_TESTS.exists() else None,
    }
    text = json.dumps(data, ensure_ascii=False, allow_nan=False).replace("<", "\\u003c")
    page = Path(__file__).with_name("screen.html").read_text(encoding="utf-8").replace("/*DATA*/", text, 1)
    out = lake.NAVER_CACHE / "screen.html"
    out.write_text(page, encoding="utf-8")
    return out


def main() -> int:
    parser = argparse.ArgumentParser(prog="va screen", description=__doc__.split("\n")[0])
    parser.add_argument("--no-open", action="store_true", help="write the page without opening it")
    args = parser.parse_args()
    book = json.loads(lake.GOLD_SOTA_PORTFOLIO.read_text(encoding="utf-8"))
    print(f"모델 장부({book['strategy']}, {book['as_of']})의 RS와 업종 추세")
    print(holdings(book).to_string(index=False, na_rep="-"))
    costs = fill_costs(strategy_trades())
    print(f"\n시가 대신 첫 30분 평균가로 체결했다면: 분봉이 있는 매매 {len(costs)}건. 양수는 시가보다 불리했다는 뜻이다(%).")
    if len(costs):
        print(costs.groupby(["market", "side"])["cost_pct"].describe()[["count", "mean", "50%", "min", "max"]].round(2).to_string())
    page = screen(book)
    print(f"\n화면: {page}")
    if not args.no_open:
        webbrowser.open(page.as_uri())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
