"""Finite JSON, data coverage and read-only diagnostics are publication contracts."""
from __future__ import annotations

import datetime as dt
import json

import pandas as pd
import pytest

from verdict import lake
from verdict.backtest import compare, fx
from verdict.ops import health
from verdict.portfolio import forward


@pytest.mark.parametrize("open_price", [None, float("nan"), float("inf"), -float("inf"), 0.0, -1.0])
def test_invalid_open_never_becomes_nonfinite_return(monkeypatch, open_price):
    frame = pd.DataFrame({"open": [open_price], "close": [100.0]}, index=pd.to_datetime(["2024-01-03"]))
    monkeypatch.setattr(forward, "_load_price", lambda *args: frame)
    scored = forward._score_entry({"ticker": "TEST", "market": "KR"}, dt.date(2024, 1, 2))
    assert scored is not None
    # Either explicitly unavailable or the documented finite close proxy, never NaN.
    json.dumps(scored, allow_nan=False)
    if scored["entry_price"] is not None:
        assert scored["entry_price"] == 100.0
        assert scored["return_pct"] == 0.0


@pytest.mark.parametrize("bad_close", [None, float("nan"), float("inf"), 0.0, -1.0])
def test_missing_valuation_is_retained_as_unavailable(monkeypatch, bad_close):
    frame = pd.DataFrame({"open": [100.0], "close": [bad_close]}, index=pd.to_datetime(["2024-01-03"]))
    monkeypatch.setattr(forward, "_load_price", lambda *args: frame)
    scored = forward._score_entry({"ticker": "TEST", "market": "KR"}, dt.date(2024, 1, 2))
    assert scored is not None
    assert scored["return_pct"] is None
    json.dumps(scored, allow_nan=False)


def test_missing_price_file_does_not_remove_signal_from_coverage(monkeypatch):
    monkeypatch.setattr(forward, "_load_price", lambda *args: None)
    scored = forward._score_entry({"ticker": "MISSING", "market": "KR"}, dt.date(2024, 1, 2))
    assert scored is not None
    assert scored["ticker"] == "MISSING"
    assert scored["return_pct"] is None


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


@pytest.fixture(scope="module")
def published_texts():
    return (lake.GOLD_BACKTEST.read_text(encoding="utf-8"), (lake.GOLD_SIGNALS / "latest.json").read_text(encoding="utf-8"))


@pytest.fixture
def published_shapes(published_texts, tmp_path, monkeypatch):
    back, latest = (json.loads(text) for text in published_texts)  # fresh copies: each case mutates them
    back_path = tmp_path / "back.json"
    latest_path = tmp_path / "latest.json"
    monkeypatch.setattr(health, "BACKTEST_PATH", back_path)
    monkeypatch.setattr(health, "SIGNALS_LATEST", latest_path)
    return back, latest, back_path, latest_path


SHAPE_CORRUPTIONS = {
    "backtest.multi_strategy=null": lambda back, latest: back.update(multi_strategy=None),
    "backtest.multi_strategy=[]": lambda back, latest: back.update(multi_strategy=[]),
    "latest.slots=str": lambda back, latest: latest.update(slots="invalid"),
    "latest.counts.open_positions=bool": lambda back, latest: latest["counts"].update(open_positions=True),
    "latest.counts.open_positions=999": lambda back, latest: latest["counts"].update(open_positions=999),
    "latest.headline_strategy=unknown": lambda back, latest: latest.update(headline_strategy="MISSING"),
}


@pytest.mark.parametrize("mutate", SHAPE_CORRUPTIONS.values(), ids=SHAPE_CORRUPTIONS.keys())
def test_shape_corruption_is_reported_not_silently_published(published_shapes, mutate):
    back, latest, back_path, latest_path = published_shapes
    mutate(back, latest)
    back_path.write_text(json.dumps(back), encoding="utf-8")
    latest_path.write_text(json.dumps(latest), encoding="utf-8")
    assert health._shape_issues()


@pytest.mark.parametrize("instant, as_of, stale", [
    ("2027-02-08T09:30:00+00:00", "2027-02-05", False),  # KR holiday, US not yet closed
    ("2026-09-27T09:30:00+00:00", "2026-09-25", False),  # weekend and KR holiday
    ("2026-10-26T05:00:00+00:00", "2026-10-23", False),  # Monday before either market closes
    ("2026-10-26T11:00:00+00:00", "2026-10-19", True),
])
def test_health_freshness_counts_only_completed_exchange_sessions(instant, as_of, stale):
    issues = health.diagnose({"backtest_as_of": as_of}, None, now=dt.datetime.fromisoformat(instant))
    assert any("세션 이상 누락" in issue for issue in issues) is stale


@pytest.mark.parametrize("feed", ["load_nasdaq", "load_gld", "load_usdkrw"])
def test_required_benchmark_failure_aborts_instead_of_substituting_a_proxy(monkeypatch, feed):
    observed = pd.Series([100.0, 101.0], index=pd.to_datetime(["2026-10-22", "2026-10-23"]))
    for name in ("load_kospi", "load_sp500", "load_nasdaq", "load_gld", "load_usdkrw"):
        monkeypatch.setattr(compare, name, lambda: observed)
    def fail():
        raise RuntimeError("required feed unavailable")
    monkeypatch.setattr(compare, feed, fail)
    monkeypatch.setattr(fx, "set_usdkrw", lambda value: pytest.fail("must not commit partial market inputs"))
    with pytest.raises(RuntimeError, match="required feed unavailable"):
        compare.load_benchmarks()


def test_one_stalled_market_blocks_even_when_the_other_is_current():
    now = dt.datetime.fromisoformat("2026-12-14T12:00:00+00:00")
    metrics = {"backtest_as_of": "2026-12-11", "latest_bar": {"KR": "2026-11-16", "US": "2026-12-11"},
               "signals_latest_exists": True, "backtest_json_valid": True, "signals_json_valid": True,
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


def test_an_account_is_stale_only_when_it_missed_a_close():
    book = {"positions": [{"market": "KR", "quote_date": "2026-12-22"}, {"market": "US", "quote_date": "2026-12-21"}]}
    assert health.account_behind({"marks": {"KR": "2026-12-21", "US": "2026-12-21"}}, book)
    assert not health.account_behind({"marks": {"KR": "2026-12-22", "US": "2026-12-21"}}, book)
    assert not health.account_behind({"marks": {"KR": "2026-12-22", "US": "2026-12-22"}}, book)


def test_a_share_in_use_with_an_old_price_is_named(tmp_path, monkeypatch):
    monkeypatch.setattr(lake, "SILVER_PRICES", tmp_path)
    for name, day in (("US_NOW", "2026-12-23"), ("US_LATE", "2026-12-22"), ("KR_000001", "2026-12-22")):
        (tmp_path / f"{name}.csv").write_text(f"date,close\n{day},1\n", encoding="utf-8")
    share = {ticker: {"market": market, "ticker": ticker, "name": ticker} for market, ticker in (("US", "NOW"), ("US", "LATE"), ("KR", "000001"))}
    late = health.late_prices({"US": "2026-12-23", "KR": "2026-12-22"}, {"open_positions": [share["NOW"], share["LATE"]], "buy_signals": []},
                              {"positions": [share["LATE"], share["000001"]]})
    assert late == ["LATE 2026-12-22"] and "LATE" in health.warnings_for({"late_prices": late}, None)[0]


def test_a_stopped_account_is_named_in_the_message():
    notes = health.warnings_for({"accounts_stale": True}, None)
    assert len(notes) == 1 and "모의 계좌" in notes[0]


def test_market_data_is_reported_from_the_second_missing_session():
    # naver-stock loads a day after the evening's check has run, so one session behind is every normal evening.
    metrics = {"market_as_of": {"KR": "2026-12-22", "US": "2026-12-21"}}
    assert health.warnings_for(metrics, None, now=dt.datetime.fromisoformat("2026-12-23T09:40:00+00:00")) == []
    late = health.warnings_for(metrics, None, now=dt.datetime.fromisoformat("2026-12-24T09:40:00+00:00"))
    assert len(late) == 2 and all("NAVER_STOCK_TOKEN" in note for note in late)


def test_a_month_end_that_was_not_decided_is_reported_the_same_evening():
    due = {"trend_due": "2026-12-30"}
    assert health.warnings_for(due, None, now=dt.datetime.fromisoformat("2026-12-29T09:40:00+00:00")) == []
    assert len(health.warnings_for(due, None, now=dt.datetime.fromisoformat("2026-12-30T09:40:00+00:00"))) == 1
