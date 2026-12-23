"""Yahoo leaves the last finished session empty (since 2026-12-23): it is built from hours, and the official bar replaces it."""

import datetime as dt

import pandas as pd
import pytest

from verdict import lake
from verdict.prices import fetch, indices, marcap, yahoo

D18, D21, D22, D23 = pd.to_datetime(["2026-12-18", "2026-12-21", "2026-12-22", "2026-12-23"])
FIELDS = ["Open", "High", "Low", "Close", "Volume"]


def answer(closes: dict[str, dict[pd.Timestamp, float]], volume=1000.0) -> pd.DataFrame:
    """What yf.download returns: (field, symbol) columns in its own order and under its own names, no row for a day nobody has."""
    close = pd.DataFrame(closes).sort_index()
    return pd.concat({field: close * 0 + volume if field == "Volume" else close for field in sorted(FIELDS)}, axis=1, names=["Price", "Ticker"])


def hours(day: pd.Timestamp, *closes: float) -> pd.DataFrame:
    at = pd.date_range(day + pd.Timedelta(hours=9.5), periods=len(closes), freq="h", tz="America/New_York")
    return pd.DataFrame({"Open": closes[0], "High": max(closes), "Low": min(closes), "Close": closes, "Volume": 100.0}, index=at)


@pytest.fixture
def vendor(tmp_path, monkeypatch):
    """Yahoo with `daily` and `hourly` to be filled in; what was asked of it is in `asked`."""
    import yfinance

    class Vendor:
        daily: dict[str, dict] = {}
        hourly: dict[str, pd.DataFrame] = {}
        stated: dict = {}
        asked: list = []

    v = Vendor()
    v.daily, v.hourly, v.stated, v.asked = {}, {}, {}, []

    def download(symbols, start, end, **_):
        v.asked.append((tuple(symbols), start, end))
        inside = {s: {d: c for d, c in v.daily.get(s, {}).items() if pd.Timestamp(start) <= d < pd.Timestamp(end)} for s in symbols}
        return answer(inside)

    class Ticker:
        def __init__(self, symbol):
            self.symbol, self.history_metadata = symbol, v.stated

        def history(self, **request):
            v.asked.append((self.symbol, request["interval"]))
            answer = v.hourly[self.symbol]
            if isinstance(answer, list):  # one answer a time; None is a refusal, which leaves no metadata either
                answer = answer.pop(0) if answer else None
            if answer is None:
                self.history_metadata = {"YF repair?": False}
            return pd.DataFrame() if answer is None else answer

    monkeypatch.setattr(yfinance, "download", download)
    monkeypatch.setattr(yfinance, "Ticker", Ticker)
    monkeypatch.setattr(yahoo, "record_raw_prices", lambda *args, **kwargs: None)
    monkeypatch.setattr(yahoo, "WAITS", (0, 0, 0))
    monkeypatch.setattr(yahoo, "_waited_in_vain", False)
    monkeypatch.setattr(lake, "SILVER_PRICES", tmp_path)
    monkeypatch.setattr(lake, "GOLD_CACHE", tmp_path / "cache")
    return v


def stated(day: pd.Timestamp, price: float, previous: float) -> dict:
    at = (day + pd.Timedelta(hours=16)).tz_localize("America/New_York")
    return {"regularMarketTime": int(at.timestamp()), "regularMarketPrice": price, "previousClose": previous,
            "exchangeTimezoneName": "America/New_York"}


def test_an_empty_last_session_is_built_from_hours_with_the_stated_close(vendor):
    vendor.daily = {"AAA": {D18: 10, D21: 11}, "BBB": {D18: 20, D21: 21, D22: 22}}
    vendor.hourly, vendor.stated = {"AAA": hours(D22, 12, 14, 13)}, stated(D22, 14.5, 11)
    bars = yahoo.daily(["AAA", "BBB"], D18.date(), D22.date())
    assert yahoo.rows(bars, "AAA").loc[D22].tolist() == [12, 14.5, 12, 14.5, 300]  # the auction closed above every hour
    assert yahoo.rows(bars, "BBB")["close"].tolist() == [20, 21, 22]
    assert [ask for ask in vendor.asked if ask[1] == "60m"] == [("AAA", "60m")]


def test_the_close_before_a_running_session_is_the_previous_one_stated():
    days = yahoo.day_bars(pd.concat([hours(D22, 12, 13), hours(D23, 14, 15)]), stated(D23, 15.2, 12.9))
    assert days["Close"].tolist() == [12.9, 15.2] and days["Low"].tolist() == [12, 14]


def test_a_share_that_does_not_answer_a_holiday_or_a_refusal_builds_nothing(vendor):
    xmas = pd.Timestamp("2026-12-25")
    vendor.daily = {"GONE": {}, "AAA": {D23: 10, pd.Timestamp("2026-12-24"): 11}, "HALT": {D22: 5, D23: 5}}
    bars = yahoo.daily(["GONE", "AAA", "HALT"], D18.date(), xmas.date())  # HALT: asked for the 24th, which nobody holds
    assert yahoo.rows(bars, "GONE").empty and yahoo.rows(bars, "HALT")["close"].tolist() == [5, 5]
    assert {ask for ask in vendor.asked if ask[1] == "60m"} == {("HALT", "60m")}


def test_a_refused_day_is_asked_for_again_and_otherwise_stays_without_a_price(vendor, capsys):
    repeated = {D18: 10, D21: 11, D22: 11}
    vendor.daily, vendor.stated = {s: repeated for s in ("LATE", "NEVER", "QUIET")}, stated(D22, 12.5, 11)
    vendor.hourly = {"LATE": [None, hours(D22, 12, 13)], "NEVER": [], "QUIET": hours(D21, 11)}
    download = answer(vendor.daily)
    download.loc[D22, "Volume"] = 0  # Yahoo's way of saying that it has no bar
    import yfinance
    yfinance.download = lambda *_, **__: download
    bars = yahoo.daily(["LATE", "NEVER"], D18.date(), D22.date())
    assert yahoo.rows(bars, "LATE")["close"].tolist() == [10, 11, 12.5]
    assert yahoo.rows(bars, "NEVER")["close"].tolist() == [10, 11] and "NEVER" in capsys.readouterr().out
    assert [symbol for symbol, interval, *_ in vendor.asked if interval == "60m"].count("NEVER") == 3
    vendor.stated = stated(D21, 11, 10)  # no trade on the 22nd: the hours are not missing, there are none
    assert yahoo.rows(yahoo.daily(["QUIET"], D18.date(), D22.date()), "QUIET")["close"].tolist() == [10, 11, 11]


def test_the_official_bar_replaces_the_built_one_and_a_held_day_is_not_built_again(vendor, monkeypatch):
    held = pd.DataFrame({field.lower(): [10.0, 11.0, 12.0] for field in FIELDS}, index=[D18, D21, D22])
    held.to_csv(lake.SILVER_PRICES / "US_AAA.csv")
    monkeypatch.setattr(fetch, "closed_bar_end", lambda market, requested: requested)
    monkeypatch.setattr(fetch, "_US_PREFETCH", {})
    vendor.daily = {"AAA": {D18: 10, D21: 11, D23: 13}}  # the 22nd is empty again
    fetch.prefetch_us_prices({"AAA": D18.date()}, D23.date())
    frame = fetch.fetch_prices_cached("US", "AAA", D18.date(), D23.date(), 0)
    assert frame["close"].tolist() == [10, 11, 12, 13] and not [ask for ask in vendor.asked if ask[1] == "60m"]
    vendor.daily["AAA"] |= {D22: 12.4, pd.Timestamp("2026-12-24"): 14}
    frame = fetch.fetch_prices_cached("US", "AAA", D18.date(), dt.date(2026, 12, 24), 0)
    assert frame["close"].tolist() == [10, 11, 12.4, 13, 14]


def test_a_fund_that_paid_out_is_fetched_whole_again(vendor, monkeypatch):
    pd.DataFrame({"close": [100.0, 101.0]}, index=[D18, D21]).to_csv(lake.SILVER_PRICES / "IDX_SPY.csv")
    monkeypatch.setattr(indices, "closed_bar_end", lambda market: D22.date())
    vendor.daily = {"SPY": {D18: 99.7, D21: 100.7, D22: 102}}  # 0.3% went ex on the 22nd
    assert indices.fetch_yahoo_index("SPY", "SPY").tolist() == [99.7, 100.7, 102]
    assert [start for _, start, _ in vendor.asked] == ["2026-12-18", "2007-01-01"]


def test_a_held_korean_session_that_the_answer_lacks_fakes_no_corporate_action():
    codes = [f"{i:06d}" for i in range(20)]
    after = pd.Timestamp("2026-12-24")
    bars = answer({code: {D21: 100, D22: 97, after: 104} for code in codes})
    bars = pd.concat([bars, pd.concat({"Stock Splits": bars["Close"] * 0}, axis=1)], axis=1)
    held = pd.DataFrame({field: [100.0, 97.0, 102.0] for field in marcap.RAW_COLUMNS}, index=[D21, D22, D23])
    listing = pd.DataFrame({"Close": 104.0, "Changes": 2.0, "Volume": 1000.0}, index=codes)
    out = marcap.raw_rows(bars, {after: listing}, pd.Series(100.0, index=codes), {code: held for code in codes})
    assert out[codes[0]].loc[after, ["Close", "Changes"]].tolist() == [104, 2]  # from the 23rd's 102, not the 22nd's 97
