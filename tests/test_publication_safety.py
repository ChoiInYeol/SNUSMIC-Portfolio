"""Finite JSON, data coverage and read-only diagnostics are publication contracts."""
from __future__ import annotations

import datetime as dt

import pytest

from verdict import lake
from verdict.ops import health


def test_csv_health_count_handles_quoted_multiline_records(tmp_path):
    path = tmp_path / "records.csv"
    path.write_text('name,value\n"line1\nline2",3\nother,4\n', encoding="utf-8")
    assert health._csv_rows(path) == 2


def test_health_dry_run_does_not_write_state(tmp_path, monkeypatch):
    health_path = tmp_path / "health.json"
    original = '{"checked_at":"2024-01-01"}'
    health_path.write_text(original, encoding="utf-8")
    monkeypatch.setattr(health, "HEALTH_PATH", health_path)
    monkeypatch.setattr(health, "collect_metrics", lambda: {"checked_at": "2024-01-02"})
    monkeypatch.setattr(health, "diagnose", lambda *args: [])
    assert health.main(["--dry-run"]) == 0
    assert health_path.read_text(encoding="utf-8") == original


def test_health_failure_is_nonzero_without_telegram(tmp_path, monkeypatch):
    monkeypatch.setattr(health, "HEALTH_PATH", tmp_path / "health.json")
    monkeypatch.setattr(health, "collect_metrics", lambda: {"checked_at": "2024-01-02"})
    monkeypatch.setattr(health, "diagnose", lambda *args: ["invalid generated data"])
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    assert health.main(["--dry-run"]) != 0
    assert not (tmp_path / "health.json").exists()


@pytest.mark.parametrize("text", ['{"value":NaN}', '{"value":Infinity}', '{"value":1e309}', '{"value":-1e309}', '{'],
                         ids=["nan", "infinity", "overflow", "negative-overflow", "truncated"])
def test_strict_publication_json_rejects_nonfinite_and_malformed(tmp_path, text):
    path = tmp_path / "invalid.json"
    path.write_text(text, encoding="utf-8")
    assert health._load_strict(path) is None
    assert not health._strict_json(path)


def evening(**changes) -> dict:
    ideas = {"as_of": "2026-12-24", "trend": {"next": "2026-12-30"}, "items": [{"weight_pct": 60.0}, {"weight_pct": 40.0}]}
    return {**ideas, **changes}


NAV = {"dates": ["2026-12-23", "2026-12-24"], "strategies": {"dual": [100, 101]}, "benchmarks": {"KOSPI": [100, 99]}}


@pytest.mark.parametrize("ideas, nav, said", [
    (evening(), NAV, []),
    (None, NAV, ["trend"]),
    (evening(items="invalid"), NAV, ["trend"]),
    (evening(as_of="soon"), NAV, ["ISO", "ends on"]),
    (evening(as_of="2999-01-01"), NAV, ["future", "ends on"]),
    (evening(items=[{"weight_pct": 60.0}]), NAV, ["whole portfolio"]),
    (evening(items=[{"weight_pct": 60.0}, {"weight_pct": 60.0}]), NAV, ["whole portfolio"]),
    (evening(items=[{"weight_pct": 110.0}, {"weight_pct": -10.0}]), NAV, ["positive"]),
    (evening(), None, ["every line"]),
    (evening(), {**NAV, "benchmarks": {"KOSPI": [100]}}, ["every line"]),
    (evening(), {"dates": ["2026-12-22", "2026-12-23"], "strategies": {"dual": [100, 101]}}, ["ends on"]),
])
def test_a_broken_portfolio_is_reported_not_silently_published(ideas, nav, said):
    issues = health._strategy_issues(ideas, nav)
    assert len(issues) == len(said) and all(word in issue for word, issue in zip(said, issues))


def test_the_published_files_pass_their_own_check():
    assert health._shape_issues() == []


@pytest.mark.parametrize("instant, as_of, stale", [
    ("2027-02-08T09:30:00+00:00", "2027-02-05", False),  # KR holiday, US not yet closed
    ("2026-09-27T09:30:00+00:00", "2026-09-25", False),  # weekend and KR holiday
    ("2026-10-26T05:00:00+00:00", "2026-10-23", False),  # Monday before either market closes
    ("2026-10-26T11:00:00+00:00", "2026-10-19", True),
])
def test_health_freshness_counts_only_completed_exchange_sessions(instant, as_of, stale):
    issues = health.diagnose({"strategy_as_of": as_of}, None, now=dt.datetime.fromisoformat(instant))
    assert any("세션 이상 누락" in issue for issue in issues) is stale


def test_one_stalled_market_blocks_even_when_the_other_is_current():
    now = dt.datetime.fromisoformat("2026-12-14T12:00:00+00:00")
    metrics = {"strategy_as_of": "2026-12-11", "latest_bar": {"KR": "2026-11-16", "US": "2026-12-11"},
               "report_performance_json_valid": True, "manifest_pdfs": 1, "transcripts_md": 1,
               "parsed_rows": 1, "performance_rows": 1, "priced_rows": 900}
    issues = health.diagnose(metrics, {"priced_rows": 1000}, now=now)
    assert any(issue.startswith("한국 시세") for issue in issues)
    assert not any(issue.startswith("미국 시세") for issue in issues)
    assert any("시세가 붙은 리포트 감소" in issue for issue in issues)
    metrics["latest_bar"]["KR"] = "2026-12-11"
    metrics["priced_rows"] = 985
    assert health.diagnose(metrics, {"priced_rows": 990}, now=now) == []
    # 12:00 UTC is after Monday's Korean close: one session behind is worth a warning, not a block.
    assert [note[:5] for note in health.warnings_for(metrics, None, now=now)] == ["한국 시세"]


def test_a_share_no_longer_asked_for_does_not_hold_its_market_back(tmp_path, monkeypatch):
    """An index member that is not strong any more is not fetched again, and its file stays on its last day."""
    monkeypatch.setattr(lake, "SILVER_PRICES", tmp_path)
    monkeypatch.setattr(lake, "GOLD_REPORT_PERFORMANCE", tmp_path / "reports.csv")
    lake.GOLD_REPORT_PERFORMANCE.write_text("market,ticker\nUS,A\nKR,000001\n", encoding="utf-8")
    for name, day in (("US_A", "2026-12-23"), ("US_B", "2026-12-15"), ("US_C", "2026-12-15"), ("KR_000001", "2026-12-24")):
        (tmp_path / f"{name}.csv").write_text(f"date,close\n{day},1\n", encoding="utf-8")
    assert health.latest_bars() == {"KR": "2026-12-24", "US": "2026-12-23"}


def test_a_holding_with_an_old_price_is_named():
    share = {"market": "US", "name": "LATE", "quote_date": "2026-12-22"}
    ideas = {"items": [share, {**share, "name": "NOW", "quote_date": "2026-12-23"}], "waiting": [{"market": "KR", "name": "가나", "quote_date": "2026-12-22"}]}
    late = health.late_prices({"US": "2026-12-23", "KR": "2026-12-22"}, ideas)
    assert late == ["LATE 2026-12-22"] and "LATE" in health.warnings_for({"late_prices": late}, None)[0]


def test_market_data_is_reported_from_the_second_missing_session():
    # naver-stock loads a day after the evening's check has run, so one session behind is every normal evening.
    metrics = {"market_as_of": {"KR": "2026-12-22", "US": "2026-12-21"}}
    assert health.warnings_for(metrics, None, now=dt.datetime.fromisoformat("2026-12-23T09:40:00+00:00")) == []
    late = health.warnings_for(metrics, None, now=dt.datetime.fromisoformat("2026-12-24T09:40:00+00:00"))
    assert len(late) == 2 and all("NAVER_STOCK_TOKEN" in note for note in late)
    funds = {"sector_funds_as_of": {"KR": "2026-12-22", "US": "2026-12-22"}}  # the sector funds come from Yahoo: another log to look at
    assert health.warnings_for(funds, None, now=dt.datetime.fromisoformat("2026-12-23T09:40:00+00:00")) == []
    late = health.warnings_for(funds, None, now=dt.datetime.fromisoformat("2026-12-24T09:40:00+00:00"))
    assert len(late) == 1 and late[0].startswith("한국 업종 ETF 순위 2거래일 지연 (마지막 2026-12-22)") and "sector fund" in late[0]


def test_a_month_end_that_was_not_decided_is_reported_the_same_evening():
    due = {"trend_due": "2026-12-30"}
    assert health.warnings_for(due, None, now=dt.datetime.fromisoformat("2026-12-29T09:40:00+00:00")) == []
    assert len(health.warnings_for(due, None, now=dt.datetime.fromisoformat("2026-12-30T09:40:00+00:00"))) == 1
