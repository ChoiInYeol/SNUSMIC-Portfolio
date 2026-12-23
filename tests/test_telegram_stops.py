"""The afternoon warning names only shares the rule would sell if the day closed here."""

import datetime as dt
import json

import pytest

from verdict import lake
from verdict.telegram import orders, stops

DAY = dt.date(2026, 12, 24)  # a Thursday; the 25th is a holiday
AT = dt.datetime(2026, 12, 24, 14, 12, tzinfo=orders.KST)


def held(ticker, stop=100.0, last=110.0, market="KR", pending=False):
    return {"ticker": ticker, "name": f"종목{ticker}", "market": market, "shares": 1200, "last_close": last, "stop": stop, "pending_exit": pending}


def test_only_a_price_below_the_stop_counts():
    positions = [held("A"), held("B"), held("C"), held("D"), held("E", last=400.0)]
    quotes = {"A": (AT, 99.0), "B": (AT, 100.0), "C": (AT, 90.0), "E": (AT, 80.0)}  # D not served, E split
    assert [p["ticker"] for p in stops.below_stop(positions, quotes)] == ["C", "A"]


def test_shares_already_sold_at_todays_open_and_us_shares_are_not_watched():
    doc = {"positions": [held("A"), held("B", pending=True), held("C", market="US"), held("D", stop=None)]}
    assert [p["ticker"] for p in stops.watched(doc)] == ["A"]


def test_the_message_gives_the_quote_time_and_the_next_trading_day():
    text = "\n".join(stops.message([{**held("A"), "price": 99.0, "at": AT}], DAY))
    assert "14:12 시세" in text and "1,200주" in text and "12월 28일(월) 시가" in text


@pytest.mark.parametrize("hour, price, sent", [(14, 99.0, 1), (14, 101.0, 0), (16, 99.0, 0)])
def test_it_sends_once_a_day_and_only_before_the_close(tmp_path, monkeypatch, hour, price, sent):
    path = tmp_path / "account.json"
    path.write_text(json.dumps({"positions": [held("A")]}), encoding="utf-8")
    calls = []
    monkeypatch.setattr(lake, "GOLD_FUNDED_ACCOUNT", path)
    monkeypatch.setattr(stops, "validate", lambda doc: None)
    monkeypatch.setattr(stops, "utc_now", lambda: AT.replace(hour=hour))
    monkeypatch.setattr(stops, "todays_quotes", lambda tickers, today: {"A": (AT, price)})
    monkeypatch.setattr(stops, "deliver", lambda chunks, scope, receipt: calls.append(scope) or 0)
    assert stops.main([]) == 0
    assert calls == ["stops:2026-12-24"] * sent


def test_no_quotes_at_all_is_a_failure(tmp_path, monkeypatch):
    path = tmp_path / "account.json"
    path.write_text(json.dumps({"positions": [held("A")]}), encoding="utf-8")
    monkeypatch.setattr(lake, "GOLD_FUNDED_ACCOUNT", path)
    monkeypatch.setattr(stops, "validate", lambda doc: None)
    monkeypatch.setattr(stops, "utc_now", lambda: AT)
    monkeypatch.setattr(stops, "todays_quotes", lambda tickers, today: {})
    assert stops.main([]) == 1
