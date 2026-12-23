"""Avoid repeated network/research work without changing financial results."""

import datetime as dt
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from verdict import lake
from verdict.backtest import chandelier, msharpe
from verdict.prices import fetch as price_fetch, marcap
from verdict.reports import parse


@pytest.mark.parametrize("index", [False, True])
def test_pre_listing_history_is_requested_once_then_only_the_missing_tail(tmp_path, monkeypatch, index):
    monkeypatch.setattr(lake, "SILVER_PRICES", tmp_path / "prices")
    monkeypatch.setattr(lake, "GOLD_CACHE", tmp_path / "cache")
    monkeypatch.setattr(price_fetch, "closed_bar_end", lambda market, requested: requested)
    calls = []
    def fetch(*args):
        start, end = args[-2:]
        calls.append((start, end))
        dates = pd.bdate_range(max(start, dt.date(2023, 12, 1)), end)
        return pd.DataFrame({"close": 100.0}, index=dates)
    monkeypatch.setattr(price_fetch, "fetch_index" if index else "fetch_prices", fetch)
    def load(start, end):
        return price_fetch.fetch_index_cached("US", start, end) if index else price_fetch.fetch_prices_cached("US", "IPO", start, end, 0)
    start = dt.date(2000, 1, 1)
    first = load(start, dt.date(2024, 1, 3))
    pd.testing.assert_frame_equal(first, load(start, dt.date(2024, 1, 3)), check_freq=False)
    assert len(calls) == 1
    assert load(start, dt.date(2024, 1, 4)).index[-1].date() == dt.date(2024, 1, 4)
    # the last week is asked for again: a restated past shows there, and an official bar replaces a built one
    assert calls[-1] == (dt.date(2023, 12, 27), dt.date(2024, 1, 4))
    earlier = dt.date(1999, 1, 1)
    load(earlier, dt.date(2024, 1, 4))
    assert calls[-1][0] == earlier and len(calls) == 3
    load(earlier, dt.date(2024, 1, 4))
    assert len(calls) == 3
    coverage = next((tmp_path / "cache" / "price_coverage").glob("*.json"))
    doc = json.loads(coverage.read_text())
    doc["first_quote"] = "2023-01-02"  # a different/replaced silver history invalidates coverage
    coverage.write_text(json.dumps(doc))
    load(earlier, dt.date(2024, 1, 4))
    assert len(calls) == 4


def test_monthly_cache_reuses_unchanged_months_and_matches_a_cold_run(monkeypatch):
    dates = pd.bdate_range("2023-11-01", "2024-04-02")
    prices = {}
    for i, ticker in enumerate(("A", "B", "C")):
        close = 100 + np.arange(len(dates)) * (0.1 + i * 0.02) + np.sin(np.arange(len(dates)))
        prices[ticker] = pd.DataFrame({"open": close, "close": close}, index=dates)
    reports = [(dt.date(2023, 11, 1), t, "report", 1) for t in prices]
    calls = []
    def weights(frame):
        calls.append(frame.index[-1])
        return {t: 1 / len(frame.columns) for t in frame.columns}
    monkeypatch.setattr(msharpe, "_msharpe_weights", weights)
    memo = {}
    early = [d.date() for d in dates if d <= pd.Timestamp("2024-03-29")]
    msharpe.run_portfolio_opt(prices, reports, early, "memo", weights_memo=memo, record_full_trades=True)
    initial_calls = len(calls)
    assert initial_calls >= 3
    full = [d.date() for d in dates]
    warm = msharpe.run_portfolio_opt(prices, reports, full, "memo", weights_memo=memo, record_full_trades=True)
    assert len(calls) == initial_calls + 1  # only the new partial month's matrix
    cold = msharpe.run_portfolio_opt(prices, reports, full, "memo", record_full_trades=True)
    pd.testing.assert_series_equal(warm["nav_df"], cold["nav_df"])
    assert warm["trades"] == cold["trades"] and warm["metrics"] == cold["metrics"]
    prices["A"].loc[pd.Timestamp("2024-01-15"), "close"] *= 1.02
    before = len(calls)
    revised = msharpe.run_portfolio_opt(prices, reports, full, "memo", weights_memo=memo, record_full_trades=True)
    assert len(calls) > before  # historical corrections invalidate affected matrices
    revised_cold = msharpe.run_portfolio_opt(prices, reports, full, "memo", record_full_trades=True)
    pd.testing.assert_series_equal(revised["nav_df"], revised_cold["nav_df"])
    assert revised["trades"] == revised_cold["trades"]


def test_daily_runs_use_the_committed_params_and_only_retune_searches(tmp_path, monkeypatch):
    import optuna
    monkeypatch.setattr(chandelier, "CHANDELIER_PARAMS_PATH", tmp_path / "chandelier_params.json")
    monkeypatch.setattr(chandelier, "OPTUNA_N_TRIALS", 1)
    monkeypatch.setattr(chandelier, "FORCE_RETUNE", False)
    dates = pd.bdate_range("2020-01-02", "2024-02-02")
    prices = {"A": pd.DataFrame({"open": 100.0, "close": 100.0}, index=dates)}
    reports = [(dt.date(2020, 1, 2), "A", "report", 1)]
    searches = []
    create = optuna.create_study
    def study(*args, **kwargs):
        searches.append(True)
        return create(*args, **kwargs)
    monkeypatch.setattr(optuna, "create_study", study)
    def simulate(prices, reports, calendar, label, **kwargs):
        nav = pd.Series(100 + np.arange(len(calendar)) + np.sin(np.arange(len(calendar))), index=pd.to_datetime(calendar))
        return {"nav_df": nav, "in_sample": {"sharpe": 1.0}, "out_of_sample": {"sharpe": calendar[-1].day}}
    monkeypatch.setattr(chandelier, "run_chandelier_parametric", simulate)
    first = chandelier.chandelier_params(prices, reports, [d.date() for d in dates[:-1]])  # no file yet: searches once
    second = chandelier.chandelier_params(prices, reports, [d.date() for d in dates])
    prices["A"].loc[pd.Timestamp("2023-06-01"), "close"] = 110  # a restated in-sample price
    chandelier.chandelier_params(prices, reports, [d.date() for d in dates])
    assert len(searches) == 1
    assert first == second
    monkeypatch.setattr(chandelier, "FORCE_RETUNE", True)
    chandelier.chandelier_params(prices, reports, [d.date() for d in dates])
    assert len(searches) == 2


def test_restated_adjusted_history_is_refetched_instead_of_spliced(tmp_path, monkeypatch):
    monkeypatch.setattr(lake, "SILVER_PRICES", tmp_path / "prices")
    monkeypatch.setattr(lake, "GOLD_CACHE", tmp_path / "cache")
    monkeypatch.setattr(price_fetch, "closed_bar_end", lambda market, requested: requested)
    monkeypatch.setattr(price_fetch, "kr_history_differs", lambda ticker, cached, as_of: False)
    basis = {"close": 100.0}
    monkeypatch.setattr(price_fetch, "fetch_prices", lambda market, ticker, start, end: pd.DataFrame(
        {"close": basis["close"]}, index=pd.bdate_range(max(start, dt.date(2024, 1, 2)), end)))
    start = dt.date(2024, 1, 1)
    price_fetch.fetch_prices_cached("KR", "SPLIT", start, dt.date(2024, 1, 3), 0)
    basis["close"] = 50.0  # 2:1 split: the vendor now reports the whole history on the new basis
    frame = price_fetch.fetch_prices_cached("KR", "SPLIT", start, dt.date(2024, 1, 4), 0)
    assert frame["close"].tolist() == [50.0, 50.0, 50.0]


def test_kr_history_that_disagrees_with_the_archive_is_refetched_even_when_current(tmp_path, monkeypatch):
    monkeypatch.setattr(lake, "SILVER_PRICES", tmp_path / "prices")
    monkeypatch.setattr(lake, "GOLD_CACHE", tmp_path / "cache")
    monkeypatch.setattr(price_fetch, "closed_bar_end", lambda market, requested: requested)
    basis = {"close": 100.0}
    monkeypatch.setattr(price_fetch, "fetch_prices", lambda market, ticker, start, end: pd.DataFrame(
        {"close": basis["close"]}, index=pd.bdate_range(max(start, dt.date(2024, 1, 2)), end)))
    start, as_of = dt.date(2024, 1, 1), dt.date(2024, 1, 3)
    monkeypatch.setattr(price_fetch, "kr_history_differs", lambda ticker, cached, as_of: False)
    price_fetch.fetch_prices_cached("KR", "BAD", start, as_of, 0)
    basis["close"] = 101.0  # the archive's regular-session close differs from what was stored
    monkeypatch.setattr(price_fetch, "kr_history_differs", lambda ticker, cached, as_of: True)
    assert price_fetch.fetch_prices_cached("KR", "BAD", start, as_of, 0)["close"].tolist() == [101.0, 101.0]


def test_kr_history_check_compares_prices_on_the_archive_basis(monkeypatch):
    raw = pd.DataFrame({"Open": [100, 54], "High": [100, 54], "Low": [100, 54], "Close": [100, 54],
                        "Changes": [0, 4], "Volume": [1, 1]}, index=pd.to_datetime(["2026-12-10", "2026-12-11"]))
    monkeypatch.setattr(marcap, "quotes", lambda ticker, start, end: raw)
    monkeypatch.setattr(marcap, "held", lambda ticker: raw[["Close", "Volume"]])
    monkeypatch.setattr(price_fetch, "closed_bar_end", lambda market, requested: requested)
    as_of = dt.date(2026, 12, 11)
    adjusted = pd.DataFrame({**dict.fromkeys(("open", "high", "low", "close"), [50.0, 54.0]), "volume": [2.0, 1.0]}, index=raw.index)  # 2:1 split already applied
    assert not price_fetch.kr_history_differs("X", adjusted, as_of)
    assert price_fetch.kr_history_differs("X", adjusted.assign(close=[100.0, 54.0]), as_of)  # split not applied
    assert price_fetch.kr_history_differs("X", adjusted.assign(volume=[1.0, 1.0]), as_of)  # to the prices, not to the volume
    assert price_fetch.kr_history_differs("X", adjusted.assign(low=[50.0, 0.0]), as_of)  # stored as halted before the official bar came
    # Yahoo served nothing after the archive: the stored later session must survive.
    stored = pd.DataFrame({"close": [25.0, 27.0, 28.0], "volume": 1.0}, index=raw.index.append(pd.DatetimeIndex(["2026-12-14"])))
    assert not price_fetch.kr_history_differs("X", stored, dt.date(2026, 12, 14))
    # A share delisted long ago has no recent quotes to compare, but its volumes.
    monkeypatch.setattr(marcap, "quotes", lambda ticker, start, end: raw.iloc[:0])
    assert not price_fetch.kr_history_differs("X", adjusted, as_of) and price_fetch.kr_history_differs("X", adjusted.assign(volume=[1.0, 1.0]), as_of)


def test_the_parse_cache_is_keyed_by_every_module_a_transcript_passes_through():
    folder = Path(parse.__file__).parent
    reached, waiting = set(), ["parse.py"]
    while waiting:
        name = waiting.pop()
        if name not in reached:
            reached.add(name)
            waiting += [f"{found}.py" for found in re.findall(r"^\s*from verdict\.reports\.(\w+) import", (folder / name).read_text(encoding="utf-8"), re.M)]
    assert sorted(parse.PARSER_SOURCES) == sorted(reached)
