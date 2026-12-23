"""Freeze today's headline signals as a point-in-time snapshot.

Reads data/gold/strategy/backtest.json (backtest/run.py) and writes
data/gold/signals/{as_of}.json once — snapshots are append-only and never rewritten, so the
forward record (portfolio/forward.py) scores signals exactly as they were published —
plus data/gold/signals/latest.json.
"""
from __future__ import annotations

import datetime as dt
import json
import sys

from verdict import lake
from verdict.prices.store import replace_atomic

SCHEMA_VERSION = "1.0"

DISCLAIMER_EN = (
    "These are backtested signals for research purposes only. "
    "They do NOT constitute investment advice. "
    "Past performance does not guarantee future results. "
    "All trading decisions and their consequences are solely your responsibility."
)
DISCLAIMER_KO = (
    "이 데이터는 백테스트 시뮬레이션 결과이며 연구 목적으로만 제공됩니다. "
    "투자 권유가 아닙니다. 과거 성과가 미래 수익을 보장하지 않습니다. "
    "실매매로 인한 모든 손익의 책임은 전적으로 사용자에게 있습니다."
)


def _generated_at() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def build_latest_signals(data: dict) -> dict:
    """Map the internal signals block to the public API shape."""
    sig = data.get("signals", {})
    params = data.get("params", {})
    regime_raw = sig.get("regime") or {}

    # open_positions: map internal fields → public fields
    def _map_position(p: dict) -> dict:
        return {
            "ticker": p.get("ticker", ""),
            "market": p.get("market", "KR"),
            "name": p.get("display_name", p.get("ticker", "")),
            "entry_date": p.get("entry_date", ""),
            "entry_price": p.get("entry_price"),
            "current_price": p.get("current_price"),
            "stop_level": p.get("stop_level"),
            "unrealized_pct": p.get("unrealized_pct"),
            "days_held": p.get("days_elapsed"),
            "entry_reason": p.get("entry_reason", ""),
            "trigger_reports": p.get("trigger_reports", []),
        }

    # buy_signals from imminent_buys
    def _map_buy(b: dict) -> dict:
        return {
            "ticker": b.get("ticker", ""),
            "market": b.get("market", "KR"),
            "name": b.get("display_name", b.get("ticker", "")),
            "signal_date": b.get("entry_basis_date") or sig.get("as_of", ""),
            "entry_basis_price": b.get("entry_basis_price"),
            "entry_reason": b.get("entry_reason", ""),
            "trigger_reports": b.get("trigger_reports", []),
        }

    # sell_signals from approaching_stop
    def _map_sell(s: dict) -> dict:
        return {
            "ticker": s.get("ticker", ""),
            "market": s.get("market", "KR"),
            "name": s.get("display_name", s.get("ticker", "")),
            "reason": "approaching_stop" if not s.get("stop_hit") else "stop_hit",
            "stop_level": s.get("stop_level"),
            "dist_to_stop_pct": s.get("dist_to_stop_pct"),
        }

    open_positions = [_map_position(p) for p in sig.get("open_positions", [])]
    approaching = sig.get("approaching_stop", [])
    sell_signals = [_map_sell(s) for s in approaching]
    buy_signals = [_map_buy(b) for b in sig.get("imminent_buys", [])]

    # parking note for regime
    regime_state = regime_raw.get("state", "ON")
    parking_label = "allweather" if params.get("headline_key", "").startswith("W_") else "kospi"

    return {
        "schema_version": SCHEMA_VERSION,
        "as_of": sig.get("as_of", ""),
        "generated_at": _generated_at(),
        "headline_strategy": sig.get("headline_strategy", params.get("headline_key", "")),
        "disclaimer": DISCLAIMER_EN,
        "disclaimer_ko": DISCLAIMER_KO,
        "regime": {
            "kospi_above_200ma": regime_state == "ON",
            "state": regime_state,
            "kospi_close": regime_raw.get("kospi_close"),
            "kospi_ma200": regime_raw.get("kospi_ma200"),
            "parking": parking_label,
            "applies": regime_raw.get("applies", False),
        },
        "slots": sig.get("slots", {}),
        "open_positions": open_positions,
        "buy_signals": buy_signals,
        "sell_signals": sell_signals,
        "counts": {
            "open_positions": len(open_positions),
            "buy_signals": len(buy_signals),
            "sell_signals": len(sell_signals),
        },
    }


def main() -> int:
    data = json.loads(lake.GOLD_BACKTEST.read_text(encoding="utf-8"))
    latest = build_latest_signals(data)
    if not latest["as_of"]:
        raise ValueError("backtest has no signals.as_of")
    lake.GOLD_SIGNALS.mkdir(parents=True, exist_ok=True)

    def write(path):
        replace_atomic(path, lambda fh: json.dump(latest, fh, ensure_ascii=False, separators=(",", ":"), allow_nan=False))

    daily = lake.GOLD_SIGNALS / f"{latest['as_of']}.json"
    if daily.exists():
        print(f"  kept {lake.rel(daily)} (snapshots are frozen at first publication)")
    else:
        write(daily)
        print(f"  wrote {lake.rel(daily)}")
    write(lake.GOLD_SIGNALS / "latest.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
