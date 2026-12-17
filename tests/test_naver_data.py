"""scripts/naver_data.py on a small database shaped like naver-stock's."""
import sqlite3
from contextlib import closing

import lake
import naver_data as nd
import pandas as pd
import pytest


@pytest.fixture(autouse=True)
def database(tmp_path, monkeypatch):
    path = tmp_path / "tables.sqlite"
    bars = [  # UTC start times
        # 08:55, 09:00, 09:05, 09:30, the 15:30 closing auction and an after-market bar in Seoul
        ("KR", "000001", "2026-12-14T23:55:00Z", 9, 9, 9, 9, 1),
        ("KR", "000001", "2026-12-15T00:00:00Z", 100, 110, 95, 105, 10),
        ("KR", "000001", "2026-12-15T00:05:00Z", 105, 120, 105, 118, 30),
        ("KR", "000001", "2026-12-15T00:30:00Z", 118, 119, 90, 100, 5),
        ("KR", "000001", "2026-12-15T06:30:00Z", 100, 100, 100, 100, 7),
        ("KR", "000001", "2026-12-15T06:40:00Z", 500, 500, 500, 500, 9),
        # 09:25, 09:30 and 10:25 in New York
        ("US", "BRKb", "2026-12-15T14:25:00Z", 1, 1, 1, 1, 1),
        ("US", "BRKb", "2026-12-15T14:30:00Z", 50, 52, 49, 51, None),
        ("US", "BRKb", "2026-12-15T15:25:00Z", 51, 53, 51, 53, 4),
    ]
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE bars_5m (market, code, time, open, high, low, close, volume)")
        db.executemany("INSERT INTO bars_5m VALUES (?,?,?,?,?,?,?,?)", bars)
        db.execute("CREATE TABLE bars_1d (market, code, date, adj_close)")
        db.executemany("INSERT INTO bars_1d VALUES (?,?,?,?)",
                       [("KR", "000001", "2026-12-15", 100), ("US", "BRKb", "2026-12-15", 53)])
        db.execute("CREATE TABLE rs_scores (date, market, code, industry, rs, rs_month_ago)")
        db.executemany("INSERT INTO rs_scores VALUES (?,?,?,?,?,?)",
                       [("2026-12-14", "US", "BRKb", "보험", 10, 10), ("2026-12-15", "US", "BRKb", "보험", 60, 40),
                        ("2026-12-16", "KR", "000001", "반도체", 70, 80)])
        db.execute("CREATE TABLE industry_trends (date, market, industry, stage, rs)")
        db.execute("INSERT INTO industry_trends VALUES ('2026-12-16', 'KR', '반도체', '둔화', 57)")
    monkeypatch.setattr(nd, "DB", path)
    nd._codes.cache_clear()
    yield path
    nd._codes.cache_clear()


def test_tickers_are_spelled_as_in_this_repo():
    assert [nd.ticker(c) for c in ("MU.O", "BRKb", "UHALb.K", "005930")] == ["MU", "BRK-B", "UHAL-B", "005930"]


def test_minutes_keep_the_regular_session_in_local_time():
    bars = nd.minutes("KR", "000001")
    assert [t.strftime("%H:%M") for t in bars.index] == ["09:00", "09:05", "09:30", "15:30"]
    assert nd.minutes("KR", "999999").empty


def test_longer_bars_are_counted_from_the_open():
    bars = nd.minutes("KR", "000001", 30)
    assert [t.strftime("%H:%M") for t in bars.index] == ["09:00", "09:30", "15:30"]
    assert bars.iloc[0].tolist() == [100, 120, 95, 118, 40]
    hour = nd.minutes("US", "BRK-B", 60)  # 09:30-10:30, not 09:00-10:00
    assert [t.strftime("%H:%M") for t in hour.index] == ["09:30"]
    assert hour.iloc[0].tolist() == [50, 53, 49, 53, 4]


def test_korean_bars_stored_before_a_split_take_the_adjusted_basis(database):
    with closing(sqlite3.connect(database)) as db, db:
        db.execute("UPDATE bars_1d SET adj_close = 20 WHERE market = 'KR'")  # 5:1 split since
    bars = nd.minutes("KR", "000001")
    assert bars["open"].iloc[0] == pytest.approx(20)
    assert bars["volume"].iloc[0] == pytest.approx(50)


def test_holdings_take_each_markets_newest_scores():
    book = {"positions": [{"market": "KR", "ticker": "000001", "name": "가", "weight_pct": 10.0},
                          {"market": "US", "ticker": "BRK-B", "name": "나", "weight_pct": 60.0},
                          {"market": "US", "ticker": "NONE", "name": "다", "weight_pct": 30.0}]}
    out = nd.holdings(book)
    assert out["ticker"].tolist() == ["BRK-B", "NONE", "000001"]
    assert out["rs"].fillna(-1).tolist() == [60, -1, 70]
    assert out["stage"].iloc[2] == "둔화"


def test_fill_costs_are_signed_by_side_and_skip_days_without_bars():
    trades = pd.DataFrame([("KR", "000001", "2026-12-15", "buy"), ("KR", "000001", "2026-12-15", "sell"),
                           ("KR", "000001", "2026-12-14", "buy")], columns=["market", "ticker", "date", "side"])
    out = nd.fill_costs(trades)
    average = ((110 + 95 + 105) / 3 * 10 + (120 + 105 + 118) / 3 * 30) / 40
    assert out["cost_pct"].tolist() == pytest.approx([average - 100, 100 - average])


def test_no_publish_step_reads_the_private_database():
    users = {p.name for p in (lake.ROOT / "scripts").rglob("*.py") if "naver_data" in p.read_text(encoding="utf-8")}
    assert users == {"naver_data.py", "naver_backtest.py", "lake.py", "va.py"}  # lake: the path; va: the `naver` command
    assert "naver" not in {step.name for step in __import__("va").STEPS}
