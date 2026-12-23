"""What an evening's list says to do must be what the backtest and the mock account trade at the same open."""

import datetime as dt

import numpy as np
import pandas as pd
import pytest

from verdict.backtest import headline, today
from verdict.market import rotation, rules, shares

MON, TUE, WED = dt.date(2026, 12, 21), dt.date(2026, 12, 22), dt.date(2026, 12, 23)


def bars(*days: dt.date) -> pd.DataFrame:
    return pd.DataFrame({"open": 10.0, "high": 10.0, "low": 10.0, "close": 10.0}, index=pd.to_datetime(days))


def waiting(evening: dt.date, korean: list[dt.date], american: list[dt.date], report: dt.date) -> set[str]:
    prices = {"005930": bars(*korean), "SDRL": bars(*american)}
    known = {ticker: [{"report_date": report, "school": "smic", "market": market, "display_name": ticker, "target_price": None, "stated_upside_pct": None}]
             for ticker, market in (("005930", "KR"), ("SDRL", "US"))}
    calendar = sorted({*korean, *american})
    assert calendar[-1] == evening
    found = today.compute_today_signals(pd.DataFrame(), prices, known, calendar, {}, "W_allweather_chandelier", [(report, t, "smic", 1) for t in known])
    return {b["ticker"] for b in found["imminent_buys"] if b["entry_pending"]}


def test_a_us_report_is_an_order_on_the_evening_its_market_opens():
    before = [dt.date(2026, 12, 17), dt.date(2026, 12, 18)]
    assert waiting(MON, [*before, MON], before, MON) == {"005930"}            # New York opens on the 21st tonight: too early
    assert waiting(TUE, [*before, MON, TUE], [*before, MON], MON) == {"SDRL"}  # Seoul has bought it, New York does tonight
    assert waiting(WED, [*before, MON, TUE, WED], [*before, MON, TUE], MON) == set()


@pytest.mark.parametrize(("last", "decided"), [("2026-11-27", "2026-10-30"), ("2026-11-30", "2026-11-30"), ("2026-12-29", "2026-11-30"), ("2026-12-30", "2026-12-30")])
def test_an_index_list_is_decided_on_the_evening_of_the_months_last_session(monkeypatch, last, decided):
    monkeypatch.setattr(rotation, "FEWEST_RATED", 5)
    monkeypatch.setattr(rules, "FEWEST_RATED", 5)
    monkeypatch.setattr(shares, "FEWEST_RATED", 5)
    days = pd.bdate_range("2025-01-01", last)
    close = pd.DataFrame(100 * np.exp(np.random.default_rng(1).normal(0, 0.02, (len(days), 6)).cumsum(axis=0)), index=days, columns=list("ABCDEF"))
    size = pd.DataFrame(1.0, index=days, columns=close.columns)
    m = shares.Market("KOSPI200", close, close, close, close, size * 1000, close["A"], pd.Series(np.nan, index=close.columns), size)
    assert str(max(rules.targets(m, today=True)).date()) == decided
    assert max(rules.targets(m)) < days[-1]  # a backtest has no session after it to trade in


def test_the_headline_changes_only_for_a_clear_lead():
    def of(w, s):
        return headline.choose_headline({headline.HEADLINE: {"in_sample": {"sharpe": w}}, "S_msharpe": {"in_sample": {"sharpe": s}}})
    assert of(0.80, 0.80) == of(0.79, 0.80) == headline.HEADLINE and of(0.80, 0.86) == "S_msharpe"
