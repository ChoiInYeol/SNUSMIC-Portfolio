"""B_36mo, retired: buy on a report, sell a fixed number of months later. The parameter grid still tests it."""
from __future__ import annotations

import datetime as dt

import pandas as pd

from verdict.backtest import costs, fx
from verdict.backtest.accounting import (
    build_pending_entries, close_trade, first_trading_day_on_or_after, get_quote, liquidate_unquoted, months_later, try_enter,
)
from verdict.backtest.config import CASH_YIELD_DAILY, MAX_POSITIONS, START_CAPITAL
from verdict.backtest.frames import has_day, price_at
from verdict.backtest.metrics import compute_result


def run_fixed_hold(
    prices: dict[str, pd.DataFrame],
    reports: list[tuple[dt.date, str, str, int]],
    calendar: list[dt.date],
    hold_months: int,
    label: str,
    ticker_reports: dict[str, list[dict]] | None = None,
    record_full_trades: bool = False,
) -> dict:
    """Immediate entry, sell after hold_months. All single reports OK (v8: no consensus gate)."""
    cash = float(START_CAPITAL)
    positions: dict[str, dict] = {}
    nav_series: list[tuple[str, float]] = []
    trades: list[dict] = []
    scheduled_exits: dict[str, dt.date] = {}

    pending_entries = build_pending_entries(reports, calendar, consensus_only=False, prices=prices)

    for day in calendar:
        day_ts = pd.Timestamp(day)
        cash *= (1 + CASH_YIELD_DAILY)  # v18: 유휴 현금 일복리 이자 (연 3% MMF 프록시)
        cash += liquidate_unquoted(positions, prices, day, trades, ticker_reports, record_full_trades)

        # Execute scheduled exits
        to_exit = [t for t, d in list(scheduled_exits.items()) if d <= day and t in positions]
        for ticker in to_exit:
            pos = positions[ticker]
            q = get_quote(prices, ticker, day)
            if q is None or float(q["open"]) <= 0:
                continue
            exit_price = float(q["open"])
            cash += pos["shares"] * exit_price * fx.rate(pos.get("market", "KR"), day) * (1 - costs.current().sell)
            trades.append(close_trade(ticker, pos, day, exit_price, f"{hold_months}개월_만기",
                                      ticker_reports, record_full_trades, None))
            del positions[ticker]
            del scheduled_exits[ticker]

        # Execute pending entries
        if day in pending_entries:
            nav_now = cash + sum(p["shares"] * p["last_close"] * p.get("fx", 1.0) for p in positions.values())
            slots = MAX_POSITIONS - len(positions)
            candidates = list({t: (t, s, nc) for t, s, nc in pending_entries[day] if t not in positions}.values())
            for ticker, source, n_clubs in candidates[:slots]:
                pos, cash = try_enter(ticker, source, n_clubs, day, prices, positions, cash, nav_now, ticker_reports)
                if pos is not None:
                    pos["entry_reason"] += f" · {hold_months}개월 고정 보유"
                    positions[ticker] = pos
                    exit_target = months_later(day, hold_months)
                    exit_day = first_trading_day_on_or_after(exit_target, calendar)
                    if exit_day:
                        scheduled_exits[ticker] = exit_day

        # Update last_close
        for ticker, pos in positions.items():
            df = prices.get(ticker)
            if df is not None and has_day(df, day_ts):
                pos["last_close"] = price_at(df, day_ts, "close")
                pos["fx"] = fx.rate(pos.get("market", "KR"), day)

        nav = cash + sum(p["shares"] * p["last_close"] * p.get("fx", 1.0) for p in positions.values())
        nav_series.append((day.isoformat(), nav))

    # Force-close remaining
    last_day = calendar[-1]
    for ticker, pos in list(positions.items()):
        trades.append(close_trade(ticker, pos, last_day, pos["last_close"], "데이터_종료_미청산",
                                  ticker_reports, record_full_trades, None))

    return compute_result(nav_series, trades, START_CAPITAL, label, open_positions=positions)
