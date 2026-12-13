from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import marcap  # noqa: E402
import rebuild_silver_prices  # noqa: E402


def raw(rows):
    """(date, close, change) rows; open/high/low equal the close."""
    df = pd.DataFrame(rows, columns=["date", "Close", "Changes"]).set_index("date")
    df.index = pd.to_datetime(df.index)
    for col in ("Open", "High", "Low"):
        df[col] = df["Close"]
    df["Volume"] = 1000
    return df[marcap.RAW_COLUMNS]


def test_a_split_scales_every_earlier_price_by_the_base_ratio():
    # 2:1 split on the 5th: KRX sets the base price to 52 (half of 104), and the close of 54 is +2 from it.
    out = marcap.adjust(raw([("2026-01-01", 100, 0), ("2026-01-02", 104, 4), ("2026-01-05", 54, 2)]))
    assert out["close"].tolist() == [50.0, 52.0, 54.0]
    assert out["open"].tolist() == out["close"].tolist()


def test_a_base_price_implying_a_move_past_the_daily_limit_is_ignored():
    # 19,590 -> 16,100 with change +4,900 implies base 11,200 and a +44% day: a data error, not an action.
    out = marcap.adjust(raw([("2025-04-03", 19590, 0), ("2025-04-04", 16100, 4900)]))
    assert out["close"].tolist() == [19590.0, 16100.0]


def test_silver_replay_adjusts_a_marcap_fetch_like_the_live_fetcher():
    rows = raw([("2026-01-01", 100, 0), ("2026-01-02", 52, 2)])
    as_text = rows.astype(str)  # bronze stores the vendor's cells as text
    pd.testing.assert_frame_equal(rebuild_silver_prices.normalise("marcap", as_text), marcap.adjust(rows))
