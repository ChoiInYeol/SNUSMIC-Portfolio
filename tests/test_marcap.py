from __future__ import annotations

import datetime as dt

import pandas as pd
import pytest

from verdict import lake
from verdict.prices import marcap, rebuild


def raw(rows):
    """(date, close, change) rows; open/high/low equal the close."""
    df = pd.DataFrame(rows, columns=["date", "Close", "Changes"]).set_index("date")
    df.index = pd.to_datetime(df.index)
    for col in ("Open", "High", "Low"):
        df[col] = df["Close"]
    df["Volume"] = 1000
    return df[marcap.RAW_COLUMNS]


def test_a_split_scales_every_earlier_price_by_the_base_ratio():
    # 2:1 split on the 5th: KRX sets the base price to 52 (half of 104), and the close of 54 is +2 from it.
    out = marcap.adjust(raw([("2026-01-01", 100, 0), ("2026-01-02", 104, 4), ("2026-01-05", 54, 2)]))
    assert out["close"].tolist() == [50.0, 52.0, 54.0]
    assert out["open"].tolist() == out["close"].tolist()
    assert (out["close"] * out["volume"]).tolist() == [100_000, 104_000, 54_000]  # the value traded, whatever the basis
    assert marcap.adjust(raw([("2026-01-01", 97, 0), ("2026-01-02", 98.7, 1.7)]))["volume"].tolist() == [1000, 1000]


@pytest.fixture
def archive(tmp_path, monkeypatch):
    """Two years of files, a session after them, and one listing."""
    rows = pd.DataFrame([("000001", "KOSPI", "2025-12-30", 104.0, 10.0), ("000001", "KOSPI", "2026-12-11", 54.0, 20.0), ("000002", "KONEX", "2026-12-11", 7.0, 1.0),
                         ("000003", "KOSDAQ", "2026-12-10", 0.0, 0.0), ("000003", "KOSDAQ", "2026-12-11", 9.0, 5.0)], columns=["Code", "Market", "Date", "Close", "Volume"])
    rows = rows.assign(Date=pd.to_datetime(rows["Date"]), Name="", Open=1.0, High=1.0, Low=1.0, Changes=0.0, Marcap=rows["Close"] * 10)
    for y, own in rows.groupby(rows["Date"].dt.year):
        own[marcap.COLUMNS].to_parquet(tmp_path / f"marcap-{y}.parquet")
    pd.DataFrame({"Code": ["000001"], "Date": ["2026-12-14"], **{c: [55] for c in marcap.RAW_COLUMNS}}).to_csv(tmp_path / "recent.csv", index=False)
    (tmp_path / "listing").mkdir()
    pd.DataFrame({"Code": ["000001"], "Name": "", "Market": "KOSPI", "Close": 60, "Changes": 5, "Stocks": 11}).to_csv(tmp_path / "listing" / "2026-12-14.csv", index=False)
    monkeypatch.setattr(lake, "MARCAP_CACHE", tmp_path)
    monkeypatch.setattr(marcap, "ARCHIVE_START", 2025)
    caches = (marcap.year, marcap._rows, marcap.listing, marcap._held, marcap._held_recent)
    for cache in caches:
        cache.cache_clear()
    yield
    for cache in caches:
        cache.cache_clear()


def test_the_held_closes_are_those_of_the_quotes_and_the_sessions_after(archive):
    assert marcap.closes("000001").to_dict() == {pd.Timestamp("2025-12-30"): 104, pd.Timestamp("2026-12-11"): 54, pd.Timestamp("2026-12-14"): 55}
    quoted = marcap.quotes("000003", dt.date(2025, 1, 1), marcap.ARCHIVE_END)["Close"]
    pd.testing.assert_series_equal(marcap.closes("000003"), quoted[quoted > 0], check_index_type=False)
    assert marcap.closes("000002").empty and marcap.closes("999999").empty  # KONEX is not scored


def test_market_value_goes_on_after_the_archive(archive):
    worth = marcap.worth(pd.DatetimeIndex(["2025-12-30", "2026-12-11", "2026-12-14"]))
    assert worth["000001"].tolist() == [1040, 540, 660] and worth["000003"].iloc[1] == 90


def test_a_base_price_implying_a_move_past_the_daily_limit_is_ignored():
    # 19,590 -> 16,100 with change +4,900 implies base 11,200 and a +44% day: a data error, not an action.
    out = marcap.adjust(raw([("2025-04-03", 19590, 0), ("2025-04-04", 16100, 4900)]))
    assert out["close"].tolist() == [19590.0, 16100.0]


def test_silver_replay_adjusts_a_marcap_fetch_like_the_live_fetcher():
    rows = raw([("2026-01-01", 100, 0), ("2026-01-02", 52, 2)])
    as_text = rows.astype(str)  # bronze stores the vendor's cells as text
    pd.testing.assert_frame_equal(rebuild.normalise("marcap", as_text), marcap.adjust(rows))


DAYS = pd.to_datetime(["2026-12-14", "2026-12-15", "2026-12-16"])


def yahoo(closes: dict[str, list], splits: dict[str, list] | None = None) -> pd.DataFrame:
    fields = {f: pd.DataFrame(closes, index=DAYS, dtype=float) for f in ("Open", "High", "Low", "Close")}
    fields["Volume"] = pd.DataFrame(1000.0, index=DAYS, columns=list(closes))
    fields["Stock Splits"] = pd.DataFrame(splits or {}, index=DAYS, dtype=float).reindex(columns=list(closes)).fillna(0)
    return pd.concat(fields, axis=1)


def krx(rows: dict[str, tuple[float, float]], volume: float = 0) -> pd.DataFrame:
    return pd.DataFrame(rows, index=["Close", "Changes"], dtype=float).T.assign(Volume=volume)


def adjusted(rows: pd.DataFrame, before: float) -> list[float]:
    """Closes adjusted over the archive's last session plus the rebuilt rows."""
    held = raw([("2026-12-11", before, 0)])
    return marcap.adjust(pd.concat([held, rows]))["close"].tolist()


# Nine unremarkable shares, so that one corporate action leaves most base prices on the previous close.
FLAT = {f"F{i}": [100, 100, 100] for i in range(9)}
FLAT_KRX = {code: (100, 0) for code in FLAT}
FLAT_BEFORE = {code: 100 for code in FLAT}


def test_a_rights_issue_yahoo_misses_is_adjusted_from_a_listing_saved_mid_session():
    # Base price 90 after a close of 100; the listing's close (95) is an intraday price, Yahoo's (99) is final.
    out = marcap.raw_rows(yahoo({"A": [100, 99, 99], **FLAT}), {DAYS[1]: krx({"A": (95, 5), **FLAT_KRX})},
                          pd.Series({"A": 100, **FLAT_BEFORE}), {})
    assert out["A"]["Close"].tolist() == [100, 99, 99]
    assert adjusted(out["A"], 100) == [90.0, 90.0, 99.0, 99.0]


def test_a_split_yahoo_already_applied_is_undone_before_krx_adjustment():
    # 2:1 on the 15th: Yahoo restates the 14th to 52, the unadjusted archive row is 104.
    bars = yahoo({"A": [52, 54, 54], **FLAT}, {"A": [0, 2, 0]})
    for listings in ({DAYS[1]: krx({"A": (54, 2), **FLAT_KRX})}, {}):  # with and without that day's listing
        out = marcap.raw_rows(bars, listings, pd.Series({"A": 100, **FLAT_BEFORE}), {})
        assert out["A"]["Close"].tolist() == [104, 54, 54]
        assert adjusted(out["A"], 100) == [50.0, 52.0, 54.0, 54.0]


def test_a_misdated_listing_is_ignored():
    # Every base price is off the previous close: the file belongs to another session.
    listing = krx({code: (110, 5) for code in ("A", *FLAT)})
    out = marcap.raw_rows(yahoo({"A": [100, 110, 110], **FLAT}), {DAYS[1]: listing}, pd.Series({"A": 100, **FLAT_BEFORE}), {})
    assert adjusted(out["A"], 100) == [100.0, 100.0, 110.0, 110.0]


def test_bars_on_the_wrong_scale_are_dropped_and_the_gap_fakes_no_action():
    out = marcap.raw_rows(yahoo({"A": [172, 172, 120], **FLAT}),
                          {day: krx({"A": (close, change), **FLAT_KRX})
                           for day, close, change in zip(DAYS, (110, 118, 120), (10, 8, 2))},
                          pd.Series({"A": 100, **FLAT_BEFORE}), {})
    assert out["A"].index.tolist() == [DAYS[2]]
    assert adjusted(out["A"], 100) == [100.0, 120.0]


@pytest.fixture
def korea(tmp_path, monkeypatch):
    """Twenty listed shares after the archive, closes that Yahoo serves of them, and an evening's update."""
    import yfinance
    codes = [f"{i:06d}" for i in range(20)]
    archive = pd.DataFrame({"Code": codes, "Market": "KOSPI", "Close": 100, "Date": pd.Timestamp(marcap.ARCHIVE_END)})
    monkeypatch.setattr(marcap, "year", lambda y: archive)
    monkeypatch.setattr(marcap, "listing", lambda day: None)
    monkeypatch.setattr(marcap, "RETRY_WAITS", (0, 0))
    monkeypatch.setattr(marcap.yahoo, "WAITS", (0,))
    monkeypatch.setattr(marcap.yahoo, "_from_hours", lambda symbol, days, adjusted: None)  # refused
    monkeypatch.setattr(lake, "MARCAP_CACHE", tmp_path)

    def update(closes: dict[str, list], through=DAYS[-1]) -> dict[str, pd.DataFrame]:
        monkeypatch.setattr(marcap, "_RECENT", {})
        monkeypatch.setattr(yfinance, "download", lambda symbols, **_: yahoo({s: closes.get(s[:6], [100] * 3) for s in symbols}).loc[:through])
        marcap.load_recent(codes, through.date(), now=dt.datetime(2026, 12, 18, tzinfo=dt.timezone.utc))
        return marcap._RECENT
    return update


def test_a_korean_session_is_taken_for_the_whole_market_or_not_at_all(korea, tmp_path):
    assert not korea({f"{i:06d}": [None] * 3 for i in range(10)}) and not (tmp_path / "recent.csv").exists()
    half = korea({f"{i:06d}": [100, 101, None] for i in range(10)})  # half of the last session is missing
    assert {tuple(rows.index) for rows in half.values()} == {(DAYS[0], DAYS[1])}
    assert {len(rows) for rows in korea({}).values()} == {3}


def test_a_share_yahoo_refused_catches_up_on_the_next_run(korea):
    assert korea({"000007": [100, None, None]}, DAYS[1])["000007"].index.tolist() == [DAYS[0]]
    assert korea({"000007": [100, 98, None]}, DAYS[1])["000007"]["Close"].tolist() == [100, 98]  # the same evening
    assert korea({"000007": [100, 98, 97]})["000007"]["Changes"].tolist() == [0, -2, -1]


def test_a_stored_session_survives_yahoo_restating_it(tmp_path, monkeypatch):
    # Rights issue on the 16th: Yahoo lowers the 14th and 15th without an event; the base price shows it.
    import yfinance
    codes = ["000001", *(f"1000{i:02d}" for i in range(20))]
    archive = pd.DataFrame({"Code": codes, "Market": "KOSPI", "Close": 100, "Date": pd.Timestamp(marcap.ARCHIVE_END)})
    listing = krx({code: (100, 0) for code in codes}).assign(Market="KOSPI")
    ex_rights = krx({"000001": (95, 5), **{code: (100, 0) for code in codes[1:]}}).assign(Market="KOSPI")
    monkeypatch.setattr(marcap, "year", lambda y: archive)
    monkeypatch.setattr(marcap, "listing", lambda day: ex_rights if day == DAYS[2].date() else listing)
    monkeypatch.setattr(lake, "MARCAP_CACHE", tmp_path)
    for first, through in (([100, 100, None], DAYS[1]), ([90, 90, 95], DAYS[2])):
        monkeypatch.setattr(marcap, "_RECENT", {})
        monkeypatch.setattr(yfinance, "download", lambda symbols, **_: yahoo(
            {s: first if s.startswith("000001") else [100, 100, 100] for s in symbols}).loc[:through])
        evening = (through + pd.Timedelta(hours=10)).tz_localize("UTC").to_pydatetime()
        marcap.load_recent(codes, through.date(), now=evening)
    assert marcap._RECENT["000001"]["Close"].tolist() == [100, 100, 95]
    assert adjusted(marcap._RECENT["000001"], 100) == [90.0, 90.0, 90.0, 95.0]


def test_a_bar_yahoo_filled_in_is_dropped_and_a_halt_is_carried():
    bars = yahoo({"GAP": [100, 100, 130], "HALT": [None, 172, None], **FLAT})
    bars.loc[DAYS[2], ("Close", "HALT")], bars.loc[DAYS[2], ("Volume", "HALT")] = 99.9, 0
    bars.loc[DAYS[1], ("Volume", "GAP")] = 0  # traded at 120 that day, Yahoo repeats 100
    listings = {DAYS[1]: krx({"GAP": (120, 20), "HALT": (100, 0), **FLAT_KRX}),
                DAYS[2]: krx({"GAP": (130, 10), "HALT": (100, 0), **FLAT_KRX})}
    out = marcap.raw_rows(bars, listings, pd.Series({"GAP": 100, "HALT": 100, **FLAT_BEFORE}), {})
    assert out["GAP"]["Close"].tolist() == [100, 130]
    assert adjusted(out["GAP"], 100) == [100.0, 100.0, 130.0]
    assert out["HALT"][["Open", "Close", "Volume"]].values.tolist() == [[0, 100, 0], [0, 100, 0]]


def test_an_unchanged_close_without_a_bar_is_a_halt_only_when_nothing_was_traded():
    bars = yahoo({"A": [100, None, None], **FLAT})
    listings = {DAYS[1]: krx({"A": (100, 0), **FLAT_KRX}, volume=500), DAYS[2]: krx({"A": (100, 0), **FLAT_KRX})}
    out = marcap.raw_rows(bars, listings, pd.Series({"A": 100, **FLAT_BEFORE}), {})
    assert out["A"]["Volume"].to_dict() == {DAYS[0]: 1000, DAYS[2]: 0}  # Yahoo's bar of the 15th is only missing


def test_the_official_bar_completes_a_stored_row_of_the_same_close():
    bars = yahoo({"A": [100, 102, 102], "B": [100, 90, 90]})
    bars.loc[DAYS[1], [("High", "A"), ("Low", "A")]] = [105, 99]
    row = raw([("2026-12-14", 100, 0), ("2026-12-15", 102, 2)])
    halt = row.assign(Open=[100.0, 0], High=[100.0, 0], Low=[100.0, 0], Volume=[1000.0, 0])
    out = marcap.raw_rows(bars, {}, pd.Series(dtype=float), {"A": halt, "B": halt})
    assert out["A"].loc[DAYS[1]].tolist() == [102, 105, 99, 102, 2, 1000]
    assert out["B"].loc[DAYS[1]].tolist() == [0, 0, 0, 102, 2, 0]  # another close: Yahoo restated it, or it is another basis
