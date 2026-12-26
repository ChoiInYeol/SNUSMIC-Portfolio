"""verdict/portfolio/signals.py: when a strategy bought what it holds and what it has sold, and what that has made."""

import numpy as np
import pandas as pd
import pytest

from verdict import lake
from verdict.backtest import costs
from verdict.factory import live, track
from verdict.factory.followed import DUAL, TOP3
from verdict.portfolio import idea_record, signals

DAYS = pd.bdate_range("2026-11-02", "2026-12-18")
FUNDS = ("SPYM", "TLT")
BUY, SELL, PARK = 1 - costs.BASE.buy, 1 - costs.BASE.sell, costs.BASE.park


@pytest.fixture
def market(tmp_path, monkeypatch):
    """Shares that stand at 100 until a day and at another price from its open on, a dollar at 1 won, and index funds that do the same."""
    monkeypatch.setattr(lake, "SILVER_PRICES", tmp_path)
    prices = {}

    def bars(changes=None) -> pd.DataFrame:
        close = pd.Series(100.0, index=DAYS)
        for day, price in (changes or {}).items():
            close[pd.Timestamp(day):] = price
        return pd.DataFrame({"open": close, "high": close, "low": close, "close": close, "volume": 1.0})

    def write(share, changes=None):
        prices[share] = bars(changes)
        prices[share].to_csv(tmp_path / f"{share}.csv", index_label="date")
    index = {"KOSPI": bars({"2026-12-01": 90}), "SP500": bars({"2026-12-01": 105}), "NASDAQ100": bars({"2026-12-01": 110})}
    for module in (idea_record, signals):
        monkeypatch.setattr(module, "index_fund", index.get)
    monkeypatch.setattr(idea_record, "load_usdkrw", lambda: pd.Series(1.0, index=DAYS))
    monkeypatch.setattr(track, "outside", lambda plan, days: np.zeros(len(days)))

    def of(one, items, records):
        """`items`: the part of the money each has; a fund of the all-weather mix has no RS."""
        won = np.column_stack([own["close"] for own in prices.values()])
        quotes = live.Quotes(DAYS, list(prices), {}, np.ones(won.shape, bool), won, won, np.zeros(won.shape, bool), [])
        return signals.of(one, [{"market": share[:2], "ticker": share[3:], "name": share[3:], "weight_pct": weight, "rs": None if share[3:] in FUNDS else 90} for share, weight in items.items()], records, {"US_A": {"name": "에이"}}, quotes)
    return write, of


def decision(day, *shares, after=0):
    return {"as_of": day, "parts": {after: {"after": after, "day": day, "shares": list(shares)}}}


def evening(record, at):
    return {**record, "recorded_at": f"{at}T09:40:00+00:00", "shares": []}


def test_a_share_counts_from_its_own_purchase_without_a_break(market):
    write, of = market
    write("US_A", {"2026-11-17": 150})                       # held all along
    write("US_B", {"2026-11-10": 200, "2026-12-08": 300})    # held, given up, and asked for again
    write("US_B2")                                           # held in between
    write("US_C", {"2026-11-20": 50})                        # given up for good
    write("US_D")                                            # new tonight
    records = [decision("2026-11-06", "US_A", "US_B", "US_C"), decision("2026-11-27", "US_A", "US_C", "US_B2"), decision("2026-12-04", "US_A", "US_B", "US_C"),
               evening(decision("2026-12-18", "US_A", "US_B", "US_D"), "2026-12-19")]
    out = of(TOP3, {"US_A": 33.33, "US_B": 33.33, "US_D": 33.33}, records)
    a, b, d = (item["signal"] for item in out["items"])
    assert a == {"day": "2026-11-06", "entry_date": "2026-11-09", "return_pct": pytest.approx(100 * (1.5 * BUY - 1), abs=0.01), "index_pct": 10, "index": "NASDAQ100", "price": 100}
    assert (b["day"], b["entry_date"], b["price"], b["return_pct"], b["index_pct"]) == ("2026-12-04", "2026-12-07", 200, pytest.approx(100 * (1.5 * BUY - 1), abs=0.01), 0)
    assert d == {"day": "2026-12-18", "entry_date": None, "return_pct": None, "index_pct": None, "index": "NASDAQ100", "price": None}  # no open yet
    # What it gave up: the last first, each at what it was sold for. The third is still held until the next open.
    assert [(p["name"], p["entry_date"], p["exit_date"], p["last"], p["return_pct"]) for p in out["sold"]["picks"]] == [
        ("B2", "2026-11-30", "2026-12-07", 100, pytest.approx(100 * (BUY * SELL - 1), abs=0.01)), ("B", "2026-11-09", "2026-11-30", 200, pytest.approx(100 * (2 * BUY * SELL - 1), abs=0.01))]
    assert {k: v for k, v in out["sold"].items() if k != "picks"} == {"day": "2026-11-06", "scored": 2, "won": 1, "avg_return_pct": pytest.approx(100 * (1.5 * BUY * SELL - 1), abs=0.01), "avg_index_pct": 5}
    assert [(p["name"], p["status"], p["entry_date"], p["last"], p["return_pct"]) for p in out["leaving"]] == [("C", "held", "2026-11-09", 50, pytest.approx(100 * (0.5 * BUY - 1), abs=0.01))]
    # The whole began with the oldest of what is held, in equal parts, and made every trade since.
    three = (1.5 + 2 + 0.5) / 3
    assert out["signal"] == {"day": "2026-11-06", "entry_date": "2026-11-09", "return_pct": pytest.approx(100 * (three * (1 + 1.5 + 1) / 3 - 1), abs=1.5),
                             "indexes": [{"key": "NASDAQ100", "return_pct": 10}, {"key": "SP500", "return_pct": 5}]}


def test_a_share_that_was_there_before_the_oldest_of_today_counts_from_its_own_purchase(market):
    """The whole begins with A. What B brought until it was sold is told from the day it was bought, a week before."""
    write, of = market
    write("US_A")
    write("US_B", {"2026-11-12": 300, "2026-11-18": 150})
    out = of(TOP3, {"US_A": 33.33}, [decision("2026-11-06", "US_B"), decision("2026-11-13", "US_A", "US_B"), decision("2026-11-20", "US_A")])
    assert (out["signal"]["day"], out["signal"]["entry_date"]) == ("2026-11-13", "2026-11-16") and out["signal"]["return_pct"] == pytest.approx(-100 / 6, abs=0.5)
    (sold,) = out["sold"]["picks"]
    assert (sold["entry_date"], sold["exit_date"], sold["return_pct"]) == ("2026-11-09", "2026-11-23", pytest.approx(100 * (1.5 * BUY * SELL - 1), abs=0.01))


def test_the_funds_count_from_the_first_part_of_the_money_that_went_into_them(market):
    write, of = market
    write("US_SPYM", {"2026-12-01": 110})
    write("US_TLT", {"2026-12-01": 95})
    write("KR_A", {"2026-11-12": 200})
    full = [f"KR_{i:02}" for i in range(DUAL.plan.hold - 1)]
    for share in full:
        write(share)
    before = [decision(day, "KR_A", *full, after=after) for day, after in (("2026-10-30", 15), ("2026-11-02", 0), ("2026-11-03", 5), ("2026-11-04", 10))]
    out = of(DUAL, {"US_SPYM": 40, "US_TLT": 60}, [*before, decision("2026-11-06", after=0), decision("2026-11-13", after=5), decision("2026-11-20", after=10), decision("2026-11-26", after=15)])
    assert [(item["signal"]["day"], item["signal"]["entry_date"], item["signal"]["index"], item["signal"]["return_pct"]) for item in out["items"]] == [
        ("2026-11-06", "2026-11-09", "SP500", pytest.approx(100 * (1.1 * BUY - 1), abs=0.01)), ("2026-11-06", "2026-11-09", "SP500", pytest.approx(100 * (0.95 * BUY - 1), abs=0.01))]
    # The whole began that day too, with three parts still in shares, one in twenty of which doubled.
    assert (out["signal"]["entry_date"], out["signal"]["indexes"]) == ("2026-11-09", [{"key": "KOSPI", "return_pct": -10}, {"key": "SP500", "return_pct": 5}])
    assert out["signal"]["return_pct"] == pytest.approx(100 * (0.75 * (1 + 1 / 20) * (BUY - PARK) * (SELL - PARK) - 0.75), abs=0.01) and out["sold"]["scored"] == 20
    # Beside the first shares again they stay as they came in, and so does the whole.
    again = of(DUAL, {"KR_A": 1.25, "US_SPYM": 39.5, "US_TLT": 59.25}, [*before, *(decision(day, after=after) for day, after in (("2026-11-06", 0), ("2026-11-13", 5), ("2026-11-20", 10), ("2026-11-26", 15))), decision("2026-11-30", "KR_A", after=0)])
    assert [item["signal"]["entry_date"] for item in again["items"]] == ["2026-12-01", "2026-11-09", "2026-11-09"] and again["signal"]["entry_date"] == "2026-11-09"
    # Funds that were left altogether are not told among the shares sold.
    gone = of(DUAL, {"KR_A": 5.0}, [*before[:3], decision("2026-11-04", after=10), decision("2026-11-06", "KR_A", *full, after=10)])
    assert gone["sold"] == {"day": None, "scored": 0, "avg_return_pct": None, "avg_index_pct": None, "won": 0, "picks": []}


def test_what_cannot_be_counted_is_left_out(market, capsys):
    write, of = market
    write("US_A")
    write("US_B", {"2026-12-01": 90})
    # Nothing is told of the whole before its first open, and nothing when a share it once held has no prices.
    out = of(TOP3, {"US_A": 33.33}, [evening(decision("2026-12-18", "US_A"), "2026-12-19")])
    assert out["signal"] is None and out["items"][0]["signal"]["entry_date"] is None
    out = of(TOP3, {"US_A": 33.33}, [decision("2026-11-06", "US_A", "US_GONE"), decision("2026-11-13", "US_A")])
    assert out["signal"] is None and out["items"][0]["signal"]["return_pct"] is not None and "US_GONE" in capsys.readouterr().out and out["sold"]["scored"] == 0
    # On the evening that asks for another share the one before is still held: the whole goes on.
    out = of(TOP3, {"US_A": 33.33}, [decision("2026-11-06", "US_B"), evening(decision("2026-12-18", "US_A"), "2026-12-19")])
    assert (out["signal"]["entry_date"], [p["name"] for p in out["leaving"]]) == ("2026-11-09", ["B"]) and out["signal"]["return_pct"] == pytest.approx(-10 / 3, abs=0.2)
    none = of(TOP3, {}, [decision("2026-11-06")])  # three shares or cash: cash is no purchase
    assert (none["items"], none["signal"], none["leaving"]) == ([], None, [])
