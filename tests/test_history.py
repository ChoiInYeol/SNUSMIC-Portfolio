"""verdict/factory/history.py: the backtest up to the first published evening, then what was published."""

import numpy as np
import pandas as pd
import pytest

from verdict import lake
from verdict.backtest import allweather
from verdict.factory import history, live, spec, track
from verdict.site.strategy import build_nav

DAYS = pd.bdate_range("2019-01-01", "2020-12-31")


@pytest.fixture
def quotes(monkeypatch):
    """Forty shares that all climb, the later ones faster, and an index that rises for the first year of the backtest's line."""
    steps = np.arange(len(DAYS))[:, None]
    close = 100 * (1 + (1 + np.arange(40) / 40) * steps / 300)
    index = pd.Series(np.where(DAYS < "2020-06-15", 100 + np.arange(len(DAYS)), 50.0), index=DAYS)
    monkeypatch.setattr(history, "load_kospi", lambda: index)
    monkeypatch.setattr(track, "parked", lambda days: np.full(len(days), 0.001))
    fields = {"close": close, "high": close, "low": close, "report_age": np.zeros(close.shape), "index": index.to_numpy()[:, None]}
    return live.Quotes(DAYS, [f"KR_{i:02}" for i in range(40)], fields, np.ones(close.shape, bool), close, close, np.zeros(close.shape, bool))


def test_each_quarter_moves_to_the_funds_the_day_after_it_decided(quotes):
    values = history.backtest(spec.load("steady-reports").plan(), quotes)
    assert values.index[0] == pd.Timestamp("2020-01-01") and values.notna().all()
    # The index falls on June 15. The quarter that decides 15 sessions after a month's end sees it on June 19, the others at
    # the end of June and 5 and 10 sessions later. Selling costs, so each of those next days earns less than its neighbours.
    moves = values.pct_change()["2020-06-17":]
    sold = moves.index[(moves < moves.shift(1) - 1e-6) & (moves < moves.shift(-1) - 1e-6)]
    assert [f"{day:%m-%d}" for day in sold] == ["06-22", "07-01", "07-08", "07-15"]
    assert moves["2020-07-16":].to_numpy() == pytest.approx(0.001) and (moves[:"2020-07-14"] > 0.0011).sum() > 15  # the funds alone, and shares before


def test_published_days_take_over_from_the_backtest(quotes, monkeypatch):
    plan = spec.load("steady-reports").plan()
    values = history.backtest(plan, quotes)
    lived = {"since": "2020-12-24", "dates": ["2020-12-25", "2020-12-28"], "rule": [1.0, -2.0]}
    line = history.line(plan, quotes, lived)
    assert line[:"2020-12-24"].equals(values[:"2020-12-24"]) and line.index[-1] == pd.Timestamp("2020-12-28")
    assert line["2020-12-28"] == pytest.approx(values["2020-12-24"] * 0.98)
    assert history.line(plan, quotes, None).equals(values)


def test_every_line_starts_at_100_the_day_before(quotes, tmp_path, monkeypatch):
    known = pd.DataFrame({"NASDAQ100": np.arange(len(DAYS)) + 1.0, "KOSPI200": 5.0}, index=DAYS)
    known.to_csv(tmp_path / "benchmarks.csv")
    monkeypatch.setattr(lake, "GOLD_BENCHMARKS", tmp_path / "benchmarks.csv")
    dollar = pd.Series(1000.0, index=DAYS); dollar["2020-06-01":] = 2000.0
    monkeypatch.setattr(history, "load_usdkrw", lambda: dollar)
    monkeypatch.setattr(history, "load_kospi_total_return", lambda: pd.Series(np.arange(len(DAYS)) + 1.0, index=DAYS))
    values = history.backtest(spec.load("steady-reports").plan(), quotes)
    others = history.rivals(values.index)
    assert list(others) == ["KOSPI", "NASDAQ100", "KOSPI200"] and others["KOSPI200"].eq(1).all()
    assert others["NASDAQ100"].iloc[-1] == pytest.approx(2 * others["KOSPI"].iloc[-1])  # in won, whose dollar doubled
    page = build_nav(history.page("steady", values, others))
    assert page["dates"][:2] == ["2019-12-31", "2020-01-01"] and {line["values"][0] for line in page["lines"]} == {100}
    assert [line["name"] for line in page["lines"]] == ["리포트 듀얼 모멘텀", "코스피", "나스닥 100", "코스피 200"] and page["as_of"] == "2020-12-31"
    said = history.evidence(values, others["KOSPI"], "2026-12-23")
    assert said["start"] == "2020-01-01" and said["low"] < said["high"] and said["made"] == "2026-12-23"


def test_a_line_without_a_price_is_an_error_not_a_gap(quotes, tmp_path, monkeypatch):
    pd.DataFrame({"SP500": 1.0}, index=DAYS[-10:]).to_csv(tmp_path / "benchmarks.csv")
    monkeypatch.setattr(lake, "GOLD_BENCHMARKS", tmp_path / "benchmarks.csv")
    monkeypatch.setattr(history, "load_usdkrw", lambda: pd.Series(1000.0, index=DAYS))
    monkeypatch.setattr(history, "load_kospi_total_return", lambda: pd.Series(1.0, index=DAYS))
    with pytest.raises(RuntimeError, match="SP500"):
        history.rivals(DAYS[DAYS >= "2020-01-01"])


def test_the_funds_the_line_needs_are_priced_from_before_its_first_day():
    from verdict.portfolio.universe import FUNDS
    assert {("US", ticker) for ticker in allweather.WEIGHTS} <= FUNDS
