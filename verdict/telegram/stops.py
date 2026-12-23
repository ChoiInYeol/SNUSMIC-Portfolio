"""The afternoon warning: Korean shares of the funded mock account trading below their stop before the close.

The rule sells at the next open only when the CLOSE is below the stop, so this is a notice, not an order. Stops
only rise, so a close below today's stop is a certain sale. Nothing is sent when no share is below. US shares are
left to the evening message: it goes out after their close and before the open they would be sold at.

Prices are Yahoo's one-minute bars, about 20 minutes late; the message states their time. They are never stored.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path

from verdict import lake
from verdict.portfolio.account.rules import price_text
from verdict.prices.calendars import is_trading_day, next_trading_day, session_close
from verdict.telegram.delivery import chunk, deliver, preview
from verdict.telegram.orders import KST, SITE, day_text, utc_now, validate

PRICE_LIMIT = 0.31  # KRX moves a share at most 30% a day: beyond it the share count changed, not its value


def todays_quotes(tickers: list[str], today: dt.date) -> dict[str, tuple[dt.datetime, float]]:
    """Each ticker's latest traded minute of `today`; a halted or unserved ticker is absent."""
    import yfinance as yf
    quotes = {}
    for suffix in (".KS", ".KQ"):  # the account does not record KOSPI or KOSDAQ
        wanted = [t for t in tickers if t not in quotes]
        if not wanted:
            break
        raw = yf.download([t + suffix for t in wanted], period="1d", interval="1m", group_by="ticker",
                          auto_adjust=False, progress=False)
        for ticker in wanted:
            if ticker + suffix not in raw.columns.get_level_values(0):
                continue
            close = raw[ticker + suffix]["Close"].dropna()
            if len(close) and (at := close.index[-1].tz_convert(KST)).date() == today:
                quotes[ticker] = (at.to_pydatetime(), float(close.iloc[-1]))
    return quotes


def watched(doc: dict) -> list[dict]:
    """Held Korean shares with a stop; one already waiting to be sold was sold at today's open."""
    return [p for p in doc["positions"] if p["market"] == "KR" and p["stop"] is not None and not p["pending_exit"]]


def below_stop(positions: list[dict], quotes: dict) -> list[dict]:
    hits = []
    for p in positions:
        if p["ticker"] not in quotes:
            continue
        at, price = quotes[p["ticker"]]
        if abs(price / p["last_close"] - 1) > PRICE_LIMIT:
            print(f"::warning::{p['ticker']}: {price} is not comparable with the last close {p['last_close']}; skipped")
        elif price < p["stop"]:
            hits.append({**p, "price": price, "at": at})
    return sorted(hits, key=lambda p: p["price"] / p["stop"])


def message(hits: list[dict], today: dt.date) -> list[str]:
    lines = [f"손절가 이탈 (모의 계좌, {max(p['at'] for p in hits):%H:%M} 시세)", ""]
    lines += [f"{p['name']} {p['shares']:,}주, 현재가 {price_text(p['price'], 'KR')}, 손절가 {price_text(p['stop'], 'KR')}" for p in hits]
    lines += ["", f"오늘 종가가 이대로면 {day_text(next_trading_day(today, 'KR').isoformat())} 시가에 매도합니다.", f"{SITE}/portfolio#account"]
    return chunk(lines, "손절가 이탈 (계속)\n")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="va stops", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dry-run", action="store_true", help="print instead of sending; also runs after the close")
    p.add_argument("--receipt", type=Path, default=lake.ROOT / "artifacts" / "telegram-stops" / "stops.json")
    args = p.parse_args(argv)
    now = utc_now(); today = now.astimezone(KST).date()
    if not is_trading_day(today, "KR"):
        print(f"{today}: KRX is closed."); return 0
    if now >= session_close(today, "KR") and not args.dry_run:
        print("::warning::started after the close; the evening message covers today"); return 0
    doc = json.loads(lake.GOLD_FUNDED_ACCOUNT.read_text(encoding="utf-8"))
    validate(doc)
    positions = watched(doc)
    if not positions:
        print("No Korean shares held."); return 0
    quotes = todays_quotes([p["ticker"] for p in positions], today)
    if missing := [p["ticker"] for p in positions if p["ticker"] not in quotes]:
        print(f"::warning::no quote today for {', '.join(missing)}")
    if not quotes:
        return 1
    hits = below_stop(positions, quotes)
    print(f"{len(hits)} of {len(quotes)} shares below their stop.")
    if not hits:
        return 0
    if args.dry_run:
        preview(message(hits, today)); return 0
    return deliver(message(hits, today), scope=f"stops:{today}", receipt=args.receipt)


if __name__ == "__main__":
    raise SystemExit(main())
