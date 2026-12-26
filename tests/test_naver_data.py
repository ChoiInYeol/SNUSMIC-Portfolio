"""verdict/market/naver.py on a small database shaped like naver-stock's."""

import json
import re
import sqlite3
from contextlib import closing

import pandas as pd
import pytest

from verdict import cli, lake
from verdict.market import index_trend, naver, publish
from verdict.site import market as market_page


@pytest.fixture(autouse=True)
def database(tmp_path, monkeypatch):
    path = tmp_path / "tables.sqlite"
    with closing(sqlite3.connect(path)) as db, db:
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
    return path


def test_tickers_are_spelled_as_in_this_repo():
    assert [naver.ticker(c) for c in ("MU.O", "BRKb", "UHALb.K", "005930")] == ["MU", "BRK-B", "UHAL-B", "005930"]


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
    market, stocks = market_page.build_market(out, {m: {"as_of": "2026-12-16", "funds": []} for m in ("KR", "US")}, {("KR", "000001"): "가", ("US", "BRK-B"): "버크셔"})
    assert market["industries"][0]["spread"] == [70] and [s["name"] for s in stocks["stocks"]] == ["가", "버크셔"]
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
    assert steps == {"verdict.market.publish": True, "verdict.market.sector_funds": True}  # without the database, or when one fails, the last values stand


def released(target, name):
    """A copy in cache/naver, named as in the release it came from."""
    target.touch()
    target.with_suffix(".version").write_text(name, encoding="utf-8")


def test_a_release_already_published_changes_nothing_but_the_evenings_index_lists(gold, monkeypatch):
    trend = {"indexes": {"KOSPI200": {"as_of": "2026-12-22"}, "KOSDAQ150": {"as_of": "2026-12-23"}}}
    monkeypatch.setattr(index_trend, "now", lambda: trend)
    monkeypatch.setattr("verdict.market.backtest.run", lambda: {"rows": []})
    fetched = []
    monkeypatch.setattr(naver, "pull", fetched.append)
    released(naver.DB, "tables-1.sqlite.xz"), released(naver.INDEX, "index-1.sqlite.xz"), released(naver.HISTORY, "history-1.sqlite.xz")
    first = publish.changes()
    assert set(first) == {lake.GOLD_MARKET_RS, lake.GOLD_MARKET_STRENGTHS, lake.GOLD_MARKET_HISTORY, lake.GOLD_INDEX_TREND} and not fetched
    for path, payload in first.items():
        path.write_text(json.dumps(payload), encoding="utf-8")
    assert publish.changes() == {lake.GOLD_INDEX_TREND: trend}
    assert set(publish.changes(backtests=True)) == {lake.GOLD_INDEX_TREND, lake.GOLD_MARKET_TESTS} and fetched == [naver.HISTORY]
    released(naver.DB, "tables-2.sqlite.xz")
    assert publish.changes()[lake.GOLD_MARKET_RS]["db"] == "tables-2.sqlite.xz"


def test_an_older_copy_never_replaces_the_lists_of_a_later_close(gold, monkeypatch):
    released(naver.DB, "tables-1.sqlite.xz"), released(naver.INDEX, "index-1.sqlite.xz")
    lake.GOLD_INDEX_TREND.write_text('{"indexes": {"KOSPI200": {"as_of": "2026-12-23"}}}', encoding="utf-8")
    monkeypatch.setattr(index_trend, "now", lambda: {"indexes": {"KOSPI200": {"as_of": "2026-12-22"}}})
    assert lake.GOLD_INDEX_TREND not in publish.changes()


def test_without_the_private_database_the_last_values_stand(gold, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(naver, "DB", tmp_path / "none.sqlite")
    assert publish.main() == 0 and not lake.GOLD_MARKET_RS.exists()
    assert "::warning::" in capsys.readouterr().out
