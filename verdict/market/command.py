"""`va naver`: fetch the private database, look at it, rerun its backtests, publish what may be shown.

    uv run va naver              # newest database, two tables, the private screen
    uv run va naver --backtest   # also rerun backtest.py (downloads the daily history)
    uv run va naver --offline    # the copies already in cache/naver
    uv run va naver --publish    # also write data/gold/market, which the site shows
    uv run va naver --auto       # refresh-daily: publish only what a newer release changes
"""
from __future__ import annotations

import argparse
import json
import webbrowser
from pathlib import Path

from verdict import lake
from verdict.market import naver
from verdict.market.publish import publish
from verdict.market.screen import fill_costs, holdings, screen, strategy_trades


def _published(path: Path, key: str) -> str | None:
    return json.loads(path.read_text(encoding="utf-8")).get(key) if path.exists() else None


def run_backtests() -> None:
    from verdict.market import backtest
    result = {"history": naver.HISTORY.with_suffix(".version").read_text(encoding="utf-8"), **backtest.run()}
    naver.BACKTEST.write_text(json.dumps(result, ensure_ascii=False, allow_nan=False), encoding="utf-8")


def auto() -> int:
    """Publish RS when the release holds a newer database, and rerun the backtests when it holds a newer history."""
    fresh_db, fresh_history = naver.newest(naver.DB) != _published(lake.GOLD_MARKET_RS, "db"), naver.newest(naver.HISTORY) != _published(lake.GOLD_MARKET_TESTS, "history")
    if not fresh_db and not fresh_history:
        print("market data is current")
        return 0
    print(naver.pull(naver.DB), naver.pull(naver.INDEX))
    if fresh_history:
        print(naver.pull(naver.HISTORY))
        run_backtests()
    publish()
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="va naver", description=__doc__.split("\n\n")[0])
    parser.add_argument("--offline", action="store_true", help="use the copies already in cache/naver")
    parser.add_argument("--backtest", action="store_true", help="rerun the RS and industry backtests")
    parser.add_argument("--publish", action="store_true", help="write data/gold/market for the website")
    parser.add_argument("--backfill", action="store_true", help="with --publish: rebuild the weekly history from the long daily one")
    parser.add_argument("--no-open", action="store_true", help="write the screen without opening it")
    parser.add_argument("--auto", action="store_true", help="publish only what a newer release changes (refresh-daily)")
    args = parser.parse_args()
    if args.auto:
        return auto()
    if not args.offline:
        print(naver.pull(naver.DB), naver.pull(naver.INDEX))
        if args.backtest:
            print(naver.pull(naver.HISTORY))
    if args.backtest:
        run_backtests()
    book = json.loads(lake.GOLD_SOTA_PORTFOLIO.read_text(encoding="utf-8"))
    print(f"\n모델 장부({book['strategy']}, {book['as_of']})의 RS와 업종 추세")
    print(holdings(book).to_string(index=False, na_rep="-"))
    costs = fill_costs(strategy_trades())
    print(f"\n시가 대신 첫 30분 평균가로 체결했다면: 분봉이 있는 매매 {len(costs)}건")
    if len(costs):
        print(costs.groupby(["market", "side"])["cost_pct"].describe()[["count", "mean", "50%", "min", "max"]].round(2).to_string())
        print("양수는 시가 체결보다 불리했다는 뜻이다(%).")
    if args.publish:
        publish(args.backfill)
    page = screen(book)
    print(f"\n화면: {page}")
    if not args.no_open:
        webbrowser.open(page.as_uri())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
