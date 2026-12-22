"""scripts/build_ideas.py: what the slot rule would buy on today's prices."""
import datetime as dt

import build_ideas as ideas
import numpy as np
import pandas as pd

TODAY = dt.date(2026, 12, 21)


def bars(last: float, end: str = "2026-12-21") -> pd.DataFrame:
    """A steady climb from 100 to `last` over 300 sessions."""
    close = pd.Series(np.linspace(100, last, 300), index=pd.bdate_range(end=end, periods=300))
    return pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1.0})


def test_the_strongest_shares_in_a_trend_come_first_with_their_stop(monkeypatch):
    prices = {"FAST": bars(400), "SLOW": bars(200), "FLAT": bars(101), "HALTED": bars(500, "2026-11-02")}
    monkeypatch.setattr(ideas, "load_prices", lambda ticker, market: prices.get(ticker))
    pool = [{"market": "US", "ticker": t, "name": t, "reason": ""} for t in ("SLOW", "FLAT", "HALTED", "MISSING", "FAST")]
    found = ideas.leaders(pool, {"US": np.linspace(-20, 20, 100)}, TODAY)
    assert [row["ticker"] for row in found] == ["FAST", "SLOW"]
    assert found[0]["price"] == 400 and found[0]["stop"] == 368 and found[0]["rs"] == 99


def test_a_share_too_weak_for_its_market_is_left_out(monkeypatch):
    monkeypatch.setattr(ideas, "load_prices", lambda ticker, market: bars(200))
    pool = [{"market": "KR", "ticker": "000001", "name": "가", "reason": ""}]
    assert ideas.leaders(pool, {"KR": np.linspace(0, 1000, 100)}, TODAY) == []
