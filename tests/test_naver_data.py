"""verdict/market/naver.py on a small database shaped like naver-stock's."""

import json
import re
import sqlite3
from contextlib import closing

import pandas as pd
import pytest

from verdict import cli, lake
from verdict.market import index_trend, naver, publish, screen
from verdict.site import market as market_page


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
        db.execute("CREATE TABLE bars_1d (market, code, date, adj_close, close DEFAULT 123.45, volume DEFAULT 1000)")
        db.executemany("INSERT INTO bars_1d (market, code, date, adj_close) VALUES (?,?,?,?)",
                       [("KR", "000001", "2026-12-15", 100), ("US", "BRKb", "2026-12-15", 53)])
        db.execute("CREATE TABLE rs_scores (date, market, code, industry, rs, rs_month_ago, rs_weighted, rs_12m, rs_6m, rs_3m, rs_1m, name, close, return_1m, return_3m, return_12m, from_high, strength DEFAULT 12.5)")
        db.executemany("INSERT INTO rs_scores VALUES (?,?,?,?,?,?,80,90,50,70,90,'',123.45,1,3,12,-5,12.5)",
                       [("2026-12-14", "US", "BRKb", "보험", 10, 10), ("2026-12-15", "US", "BRKb", "보험", 60, 40),
                        ("2026-12-16", "KR", "000001", "반도체", 70, 80)])
        db.execute("CREATE TABLE industry_trends (date, market, industry, stage, rs, rs_month_ago, stocks, strong, return_1m, return_3m)")
        db.execute("INSERT INTO industry_trends VALUES ('2026-12-16', 'KR', '반도체', '둔화', 57, 60, 1, 0, 1, 3)")
        db.execute("CREATE TABLE market_ranking_latest (exchange, code, market_cap, per, pbr, roe, operating_profit_growth, foreign_ratio, dividend_yield)")
        db.executemany("INSERT INTO market_ranking_latest VALUES ('KRX',?,?,?,?,?,?,?,?)",
                       [("000001", 777001, 8.88, 0.5, 20, 30, 40, 1), ("000002", 777002, -3.21, 1.5, -5, -9, 10, None), ("000003", 777003, 16.66, 1.0, 10, 5, 20, 2)])
        db.execute("CREATE TABLE us_list_latest (symbol, market_cap, dividend_yield)")
        db.executemany("INSERT INTO us_list_latest VALUES (?,?,?)", [("AAPL.O", 777009, 0.4), ("BRKb", 777008, None)])
        db.execute("CREATE TABLE market_groups_latest (kind, group_code, name)")
        db.execute('CREATE TABLE market_group_members_latest (kind, "group", code, name)')
        db.execute("INSERT INTO market_groups_latest VALUES ('industry', '1', '제약')")
        db.executemany("INSERT INTO market_group_members_latest VALUES ('industry', '1', ?, ?)", [("000009", "작은제약"), ("000008", "안 쓴 회사")])
    monkeypatch.setattr(naver, "DB", path)
    naver._codes.cache_clear()
    yield path
    naver._codes.cache_clear()


def test_tickers_are_spelled_as_in_this_repo():
    assert [naver.ticker(c) for c in ("MU.O", "BRKb", "UHALb.K", "005930")] == ["MU", "BRK-B", "UHAL-B", "005930"]


def test_minutes_keep_the_regular_session_in_local_time():
    bars = naver.minutes("KR", "000001")
    assert [t.strftime("%H:%M") for t in bars.index] == ["09:00", "09:05", "09:30", "15:30"]
    assert naver.minutes("KR", "999999").empty


def test_longer_bars_are_counted_from_the_open():
    bars = naver.minutes("KR", "000001", 30)
    assert [t.strftime("%H:%M") for t in bars.index] == ["09:00", "09:30", "15:30"]
    assert bars.iloc[0].tolist() == [100, 120, 95, 118, 40]
    hour = naver.minutes("US", "BRK-B", 60)  # 09:30-10:30, not 09:00-10:00
    assert [t.strftime("%H:%M") for t in hour.index] == ["09:30"]
    assert hour.iloc[0].tolist() == [50, 53, 49, 53, 4]


def test_special_hours_replace_the_regular_session():
    assert naver.session("US", "2026-12-23") == ("09:30", "15:55")
    assert naver.session("US", "2026-12-24") == ("09:30", "12:55")  # closes at 13:00; what follows is after hours
    assert naver.session("KR", "2026-11-19") == ("10:00", "16:30")  # the closing auction prints at the close


def test_after_hours_bars_of_a_short_day_are_left_out(database):
    with closing(sqlite3.connect(database)) as db, db:
        db.executemany("INSERT INTO bars_5m VALUES ('US', 'BRKb', ?, 60, 60, 60, 60, 1)",
                       [("2026-12-24T17:55:00Z",), ("2026-12-24T18:00:00Z",)])
    bars = naver.minutes("US", "BRK-B")
    assert [t.strftime("%d %H:%M") for t in bars.index][-1] == "24 12:55"


def test_korean_bars_stored_before_a_split_take_the_adjusted_basis(database):
    with closing(sqlite3.connect(database)) as db, db:
        db.execute("UPDATE bars_1d SET adj_close = 20 WHERE market = 'KR'")  # 5:1 split since
    bars = naver.minutes("KR", "000001")
    assert bars["open"].iloc[0] == pytest.approx(20)
    assert bars["volume"].iloc[0] == pytest.approx(50)


def test_holdings_take_each_markets_newest_scores():
    book = {"positions": [{"market": "KR", "ticker": "000001", "name": "가", "weight_pct": 10.0},
                          {"market": "US", "ticker": "BRK-B", "name": "나", "weight_pct": 60.0},
                          {"market": "US", "ticker": "NONE", "name": "다", "weight_pct": 30.0}]}
    out = screen.holdings(book)
    assert out["ticker"].tolist() == ["BRK-B", "NONE", "000001"]
    assert out["rs"].fillna(-1).tolist() == [60, -1, 70]
    assert out["stage"].iloc[2] == "둔화"


def test_fill_costs_are_signed_by_side_and_skip_days_without_bars():
    trades = pd.DataFrame([("KR", "000001", "2026-12-15", "buy"), ("KR", "000001", "2026-12-15", "sell"),
                           ("KR", "000001", "2026-12-14", "buy")], columns=["market", "ticker", "date", "side"])
    out = screen.fill_costs(trades)
    average = ((110 + 95 + 105) / 3 * 10 + (120 + 105 + 118) / 3 * 30) / 40
    assert out["cost_pct"].tolist() == pytest.approx([average - 100, 100 - average])


def test_a_share_is_placed_in_its_market_by_rank_only():
    out = publish.standings()
    assert out.loc["KR"]["size"].to_dict() == {"000001": 3, "000002": 2, "000003": 1}
    earnings = out.loc["KR"]["earnings"]
    assert earnings["000001"] == 99 and earnings["000003"] == 1 and pd.isna(earnings["000002"])  # a loss has no price for its earnings
    assert out.loc["KR"]["book"].to_dict() == {"000001": 99, "000002": 1, "000003": 50}
    assert out.loc[("US", "BRK-B"), "size"] == 2 and out.loc["US"]["roe"].isna().all()


@pytest.fixture
def gold(tmp_path, monkeypatch):
    """An empty data/gold/market, and one report each on a rated share, a small one and an unknown one."""
    for name in ("GOLD_MARKET_HISTORY", "GOLD_MARKET_RS", "GOLD_MARKET_STRENGTHS", "GOLD_MARKET_TESTS", "GOLD_INDEX_TREND", "GOLD_REPORT_DATASET"):
        monkeypatch.setattr(lake, name, tmp_path / f"{name}.json")
    monkeypatch.setattr(lake, "rel", str)
    monkeypatch.setattr(naver, "recent_daily", lambda market: pd.DataFrame({"close": []}, index=pd.MultiIndex.from_arrays([pd.DatetimeIndex([]), []], names=["date", "ticker"])))
    lake.GOLD_REPORT_DATASET.write_text(json.dumps({"records": [{"market": "KR", "ticker": t} for t in ("000001", "000009", "999999")]}), encoding="utf-8")
    for name in ("INDEX", "HISTORY"):  # neither is here yet
        monkeypatch.setattr(naver, name, tmp_path / f"{name.lower()}.sqlite")
    monkeypatch.setattr("sys.argv", ["publish"])


def test_published_files_hold_computed_fields_only(gold):
    assert publish.main() == 0
    text = lake.GOLD_MARKET_RS.read_text(encoding="utf-8")
    for private in ("123.45", "close", "7770", "8.88", "16.66"):
        assert private not in text + lake.GOLD_MARKET_STRENGTHS.read_text(encoding="utf-8") + lake.GOLD_MARKET_HISTORY.read_text(encoding="utf-8")
    out = json.loads(text)
    assert out["as_of"] == {"KR": "2026-12-16", "US": "2026-12-15"}
    assert {s["ticker"]: s["name"] for s in out["stocks"]} == {"000001": "000001", "BRK-B": "BRK-B"}  # an empty name becomes the ticker
    assert out["unranked"] == [{"market": "KR", "ticker": "000009", "name": "작은제약", "industry": "제약"}]  # written about, too small to be ranked
    book = {"strategy": "S", "as_of": "2026-12-16", "positions": [
        {"market": "KR", "ticker": "000001", "name": "000001", "weight_pct": 60, "return_pct": 1},
        {"market": "US", "ticker": "NONE", "name": "NONE", "weight_pct": 40, "return_pct": 2}]}
    market, stocks = market_page.build_market(out, book, {("KR", "000001"): "가", ("US", "BRK-B"): "버크셔"})
    assert market["industries"][0]["spread"] == [70] and [s["name"] for s in stocks["stocks"]] == ["가", "버크셔"]
    assert [(p["ticker"], p["industry"]) for p in market["book"]["positions"]] == [("000001", market["industries"][0]["name"]), ("NONE", None)]
    lake.GOLD_MARKET_RS.write_text(json.dumps({"stocks": [{"market": "KR"}] * 10}), encoding="utf-8")
    assert publish.ranks() == {}  # one Korean share where ten were rated: the load stopped halfway


def test_only_the_market_step_and_the_price_batch_read_the_private_database():
    package = lake.ROOT / "verdict"
    reads = re.compile(r"^\s*from verdict\.market(\.naver import| import .*\bnaver\b)", re.M)
    users = {p.relative_to(package).as_posix() for p in package.rglob("*.py") if reads.search(p.read_text(encoding="utf-8"))}
    assert {name for name in users if not name.startswith("market/")} == {
        "reports/sectors.py",  # `factory build`, by hand
        "portfolio/universe.py"}  # whose prices to fetch: nobody's without the database
    steps = {step.module: step.optional for step in cli.STEPS if step.module.startswith("verdict.market")}
    assert steps == {"verdict.market.publish": True}  # without it, or when it fails, the last values stand


def released(target, name):
    """A copy in cache/naver, named as in the release it came from."""
    target.touch()
    target.with_suffix(".version").write_text(name, encoding="utf-8")


def test_a_release_already_published_changes_nothing_but_the_evenings_index_lists(gold, monkeypatch):
    trend = {"indexes": {"KOSPI200": {"as_of": "2026-12-22"}, "KOSDAQ150": {"as_of": "2026-12-23"}}}
    monkeypatch.setattr(index_trend, "now", lambda: trend)
    monkeypatch.setattr("verdict.market.backtest.run", lambda: {"rows": []})
    released(naver.DB, "tables-1.sqlite.xz"), released(naver.INDEX, "index-1.sqlite.xz"), released(naver.HISTORY, "history-1.sqlite.xz")
    first = publish.changes()
    assert set(first) == {lake.GOLD_MARKET_RS, lake.GOLD_MARKET_STRENGTHS, lake.GOLD_MARKET_HISTORY, lake.GOLD_INDEX_TREND, lake.GOLD_MARKET_TESTS}
    for path, payload in first.items():
        path.write_text(json.dumps(payload), encoding="utf-8")
    assert publish.changes() == {lake.GOLD_INDEX_TREND: trend}
    assert set(publish.changes(backtests=True)) == {lake.GOLD_INDEX_TREND, lake.GOLD_MARKET_TESTS}
    released(naver.DB, "tables-2.sqlite.xz")
    assert publish.changes()[lake.GOLD_MARKET_RS]["db"] == "tables-2.sqlite.xz"


def test_an_older_copy_never_replaces_the_lists_of_a_later_close(gold, monkeypatch):
    released(naver.DB, "tables-1.sqlite.xz"), released(naver.INDEX, "index-1.sqlite.xz")
    lake.GOLD_INDEX_TREND.write_text('{"indexes": {"KOSPI200": {"as_of": "2026-12-23"}}}', encoding="utf-8")
    monkeypatch.setattr(index_trend, "now", lambda: {"indexes": {"KOSPI200": {"as_of": "2026-12-22"}}})
    assert lake.GOLD_INDEX_TREND not in publish.changes()


def test_the_long_history_is_fetched_only_when_it_is_newer_than_the_tests(gold, monkeypatch):
    fetched = []
    monkeypatch.setattr(naver, "pull", lambda target: fetched.append(target) or target.name)
    monkeypatch.setattr(naver, "newest", lambda target: "history-1.sqlite.xz")
    naver.main()
    assert fetched == [naver.DB, naver.INDEX, naver.HISTORY]
    lake.GOLD_MARKET_TESTS.write_text('{"history": "history-1.sqlite.xz"}', encoding="utf-8")
    fetched.clear(); naver.main()
    assert fetched == [naver.DB, naver.INDEX]


def test_without_the_private_database_the_last_values_stand(gold, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(naver, "DB", tmp_path / "none.sqlite")
    assert publish.main() == 0 and not lake.GOLD_MARKET_RS.exists()
    assert "::warning::" in capsys.readouterr().out
