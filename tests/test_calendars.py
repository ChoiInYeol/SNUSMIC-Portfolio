"""KR/US holiday tables: which day trades next, when a session closes, and what the browser is told of it."""

import datetime as dt

import pytest

from verdict.prices import calendars

D = dt.date.fromisoformat


@pytest.mark.parametrize("market, day, expected", [
    ("KR", "2026-09-23", "2026-09-28"),  # 추석 9/24-25 + weekend
    ("KR", "2026-10-02", "2026-10-06"),  # 개천절 대체휴일 10/5
    ("KR", "2026-12-30", "2027-01-04"),  # 연말 휴장일 12/31 + 신정
    ("US", "2026-11-25", "2026-11-27"),  # Thanksgiving; KR trades that day
    ("US", "2026-07-02", "2026-07-06"),  # Independence Day observed 7/3
])
def test_next_trading_day_skips_each_markets_own_holidays(market, day, expected):
    assert calendars.next_trading_day(D(day), market) == D(expected)


def test_markets_do_not_share_holidays_and_uncovered_years_fail_closed():
    assert calendars.is_trading_day(D("2026-11-26"), "KR") and not calendars.is_trading_day(D("2026-11-26"), "US")
    assert calendars.is_trading_day(D("2026-10-09"), "US") and not calendars.is_trading_day(D("2026-10-09"), "KR")
    with pytest.raises(ValueError, match="does not cover"):
        calendars.is_trading_day(D("2028-01-03"), "KR")


# Verified 2026-10-20: NYSE = nyse.com/markets/hours-calendars (equals exchange_calendars 4.13.2 XNYS);
# KRX = exchange_calendars 4.13.2 XKRX plus the KRX 2026-05-20 announcement (06-03 election, 07-17 제헌절),
# which that library does not list yet. 2027-05-03 and 07-19 = the
# substitute days in the government's 2027 calendar (2026-06-29).
VERIFIED_CLOSURES = {
    "KR": {"2026-01-01", "2026-02-16", "2026-02-17", "2026-02-18", "2026-03-02", "2026-05-01", "2026-05-05",
           "2026-05-25", "2026-06-03", "2026-07-17", "2026-08-17", "2026-09-24", "2026-09-25", "2026-10-05",
           "2026-10-09", "2026-12-25", "2026-12-31", "2027-01-01", "2027-02-08", "2027-02-09", "2027-03-01",
           "2027-05-03", "2027-05-05", "2027-05-13", "2027-07-19", "2027-08-16", "2027-09-14", "2027-09-15", "2027-09-16", "2027-10-04",
           "2027-10-11", "2027-12-27", "2027-12-31"},
    "US": {"2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25", "2026-06-19", "2026-07-03",
           "2026-09-07", "2026-11-26", "2026-12-25", "2027-01-01", "2027-01-18", "2027-02-15", "2027-03-26",
           "2027-05-31", "2027-06-18", "2027-07-05", "2027-09-06", "2027-11-25", "2027-12-24"},
}


@pytest.mark.parametrize("market", ["KR", "US"])
def test_weekday_closures_match_the_verified_exchange_calendars(market):
    import pandas as pd
    closed = {d.date().isoformat() for d in pd.bdate_range("2026-01-01", "2027-12-31") if not calendars.is_trading_day(d.date(), market)}
    assert closed == VERIFIED_CLOSURES[market] == set(calendars.unusual_days(market, 2026)["closed"])  # the last is the browser's list


@pytest.mark.parametrize("today, ended, following", [
    ("2026-12-23", "2026-12-18", "2026-12-24"),
    ("2026-12-24", "2026-12-24", "2026-12-31"),  # Christmas is a Friday: the week ends a day early
    ("2026-12-28", "2026-12-24", "2026-12-31"),
    ("2026-12-31", "2026-12-31", "2027-01-08"),
    ("2027-01-02", "2026-12-31", "2027-01-08"),  # a Saturday
    ("2027-03-25", "2027-03-25", "2027-04-02"),  # before Good Friday
])
def test_a_week_ends_with_its_last_session(today, ended, following):
    assert calendars.week_ended(D(today), "US") == D(ended) and calendars.week_end(D(today), "US") == D(following)


@pytest.mark.parametrize("told, seoul, new_york", [
    ("2026-12-26T19:00", "2026-12-28", "2026-12-28"),  # a Saturday
    ("2026-12-28T18:35", "2026-12-29", "2026-12-28"),  # an evening: New York opens first
    ("2026-12-28T23:29", "2026-12-29", "2026-12-28"),
    ("2026-12-28T23:30", "2026-12-29", "2026-12-29"),  # the open itself is too late
    ("2026-12-29T00:10", "2026-12-29", "2026-12-29"),
    ("2026-12-30T18:35", "2027-01-04", "2026-12-30"),  # Seoul closes for the year
    ("2027-01-04T09:30", "2027-01-04", "2027-01-04"),  # and opens an hour late in the new one
    ("2027-01-04T10:00", "2027-01-05", "2027-01-04"),
])
def test_something_told_is_traded_at_the_first_open_after_it(told, seoul, new_york):
    told = dt.datetime.fromisoformat(f"{told}+09:00")
    assert (calendars.first_open(told, "KR"), calendars.first_open(told, "US")) == (D(seoul), D(new_york))


def test_a_session_ends_with_its_close():
    assert [calendars.market_close(D(day), market).isoformat() for market, day in (("KR", "2026-12-28"), ("US", "2026-12-28"), ("US", "2026-12-24"))] == [
        "2026-12-28T06:30:00+00:00", "2026-12-28T21:00:00+00:00", "2026-12-24T18:00:00+00:00"]


def test_sessions_with_other_hours():
    assert calendars.unusual_days("KR", 2026)["hours"]["2027-01-04"] == [600, 930]
    assert calendars.unusual_days("US", 2026)["hours"]["2026-12-24"] == [570, 780]


@pytest.mark.parametrize("market, instant, expected", [
    ("KR", "2026-11-19T07:44:00+00:00", "2026-11-18"),  # CSAT day 16:44 KST: closes 16:30, not yet settled
    ("KR", "2026-11-19T07:45:00+00:00", "2026-11-19"),  # 16:45 KST = close + 15 minutes
    ("KR", "2026-11-18T06:45:00+00:00", "2026-11-18"),  # regular day unchanged: 15:45 KST
    ("US", "2026-11-27T18:15:00+00:00", "2026-11-26"),  # 13:15 NY early close + 15: still held to 16:15 NY
    # (prices/clock.py leaves holidays to the vendor, so Thanksgiving 11-26 is the calendar ceiling here)
    ("US", "2026-11-27T21:15:00+00:00", "2026-11-27"),
])
def test_shared_market_clock_waits_for_late_special_closes_only(market, instant, expected):
    from verdict.prices.clock import closed_bar_end
    assert closed_bar_end(market, now=dt.datetime.fromisoformat(instant)).isoformat() == expected
