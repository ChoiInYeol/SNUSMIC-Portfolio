"""Korean daily quotes: the held FinanceData/marcap archive through ARCHIVE_END, Yahoo after it.

The archive (one parquet per year of every KRX share's daily close, change and market cap, delisted
names included) was deleted from GitHub between 2026-12-13 and 2026-12-14. The files in cache/marcap
cannot be downloaded again; docs/OPS.md says how to restore them from the private backup. KRX itself is not queried: its terms forbid
automated collection.

Sessions after ARCHIVE_END are rebuilt in the archive's layout (unadjusted rows with the day's change)
and kept in cache/marcap/recent.csv:
- open/high/low/close/volume from Yahoo, whose regular-session closes matched the archive on every
  one of 3,600 sampled bars (2026-11-02..12-11);
- the KRX base price (close - change) from the daily listing in FinanceData/fdr_krx_data_cache. It is
  fixed before the open, so it is right even in files that repository last saved mid-session. Their
  closes are not: they can be intraday or after-hours prices, and are used only as a scale check.
  Their volume tells a halted share from one whose bar Yahoo did not serve.

Prices are adjusted the way KRX adjusts them: on a day with a corporate action the base price differs
from the previous close, and every earlier price is scaled by that ratio. Yahoo alone misses rights
issues and capital reductions. On 2025-01..2026-09 this reproduced pykrx's adjusted closes for 674 of
678 tickers; of the other four, three were adjustments pykrx missed, and one was a bad base price,
which the daily-limit guard below drops.
"""
from __future__ import annotations

import datetime as dt
import functools
import io
import time
import urllib.request

import numpy as np
import pandas as pd

from verdict import lake
from verdict.files import replace_atomic
from verdict.prices import yahoo
from verdict.prices.calendars import is_trading_day

ARCHIVE_START = 2006
ARCHIVE_END = dt.date(2026, 12, 11)  # last session in the held archive
LISTING_URL = "https://raw.githubusercontent.com/FinanceData/fdr_krx_data_cache/master/data/listing/krx/{day}.csv"
COLUMNS = ["Code", "Name", "Market", "Date", "Open", "High", "Low", "Close", "Changes", "Volume", "Marcap"]
LISTING_COLUMNS = ["Code", "Name", "Market", "Close", "Changes", "Stocks", "Volume"]
MARKETS = {"KOSPI": "KOSPI", "KOSDAQ": "KOSDAQ", "KOSDAQ GLOBAL": "KOSDAQ"}  # KONEX is not scored
YAHOO_SUFFIX = {"KOSPI": ".KS", "KOSDAQ": ".KQ"}
DAILY_LIMIT = 0.30  # KRX price limit; a base price implying a larger move is a data error, not an action
SCALE_LIMIT = DAILY_LIMIT + 0.005
MIN_UNCHANGED_BASE = 0.9  # share of base prices equal to the previous close; a misdated listing has about 0.1
RAW_COLUMNS = ["Open", "High", "Low", "Close", "Changes", "Volume"]
RETRY_WAITS = (0, 60, 180)  # seconds before each download round; Yahoo rate-limits bursts
SETTLED_AT = pd.Timedelta(hours=18)  # KST; a bar seen earlier on its own day is used but not stored
KST = dt.timezone(dt.timedelta(hours=9))
MAX_MISSING = 0.05  # share of listed tickers that may come back empty (long halts)

_RECENT: dict[str, pd.DataFrame] = {}  # unadjusted rows after ARCHIVE_END per code, filled by load_recent


@functools.cache
def year(y: int) -> pd.DataFrame:
    """One year of the held archive."""
    path = lake.MARCAP_CACHE / f"marcap-{y}.parquet"
    if not path.exists():
        raise FileNotFoundError(f"{path} is missing and its source no longer exists; restore the backup (docs/OPS.md)")
    df = pd.read_parquet(path, columns=COLUMNS)
    df = df[df["Market"].isin(MARKETS)].astype({"Code": str, "Name": "category", "Market": "category"})
    df["Date"] = pd.to_datetime(df["Date"])
    return df.sort_values(["Code", "Date"], kind="stable").reset_index(drop=True)


@functools.cache
def listing(day: dt.date) -> pd.DataFrame | None:
    """Every KRX share on one session, indexed by code; None when the file is absent or blank (a holiday,
    a failed collection). Past days are kept: names, base prices and share counts no longer change."""
    path = lake.MARCAP_CACHE / "listing" / f"{day}.csv"
    if path.exists():
        return pd.read_csv(path, dtype={"Code": str}).reindex(columns=LISTING_COLUMNS).set_index("Code")
    try:
        with urllib.request.urlopen(LISTING_URL.format(day=day), timeout=30) as response:
            df = pd.read_csv(io.BytesIO(response.read()), dtype={"Code": str})[LISTING_COLUMNS]
    except urllib.error.HTTPError as exc:
        if exc.code != 404:
            print(f"::warning::KRX listing {day} unavailable (HTTP {exc.code})", flush=True)
        return None
    except (OSError, KeyError, ValueError) as exc:
        print(f"::warning::KRX listing {day} unavailable ({type(exc).__name__})", flush=True)
        return None
    for column in ("Close", "Changes", "Stocks", "Volume"):
        df[column] = pd.to_numeric(df[column], errors="coerce")
    df = df[df["Market"].isin(MARKETS)].dropna(subset=["Close", "Changes"])
    if df.empty:
        return None
    if day < dt.datetime.now(KST).date():
        replace_atomic(path, lambda fh: df.to_csv(fh, index=False))
    return df.set_index("Code")


def latest_listing(on_or_before: dt.date) -> pd.DataFrame | None:
    """The newest usable listing of the last ten days."""
    days = (on_or_before - dt.timedelta(days=n) for n in range(10))
    return next((df for day in days if day.weekday() < 5 and (df := listing(day)) is not None), None)


def boards() -> dict[str, str]:
    """KOSPI or KOSDAQ per listed code, from the newest stored listing and, for shares gone since, the archive's last day."""
    last = year(ARCHIVE_END.year)
    last = last[last["Date"] == pd.Timestamp(ARCHIVE_END)]
    held = dict(zip(last["Code"], last["Market"].astype(str)))
    stored = max((lake.MARCAP_CACHE / "listing").glob("*.csv"), default=None)
    if stored:
        held |= pd.read_csv(stored, dtype={"Code": str}).set_index("Code")["Market"].to_dict()
    return {code: MARKETS[market] for code, market in held.items()}


def stored_recent() -> pd.DataFrame:
    """Every kept row after ARCHIVE_END: sessions first seen after they had closed."""
    path = lake.MARCAP_CACHE / "recent.csv"
    if not path.exists():
        return pd.DataFrame(columns=["Code", "Date", *RAW_COLUMNS])
    return pd.read_csv(path, dtype={"Code": str}, parse_dates=["Date"])


def load_recent(codes: list[str], end: dt.date, *, now: dt.datetime | None = None) -> None:
    """Bring cache/marcap/recent.csv up to `end` and serve it, with today's bars, through quotes().

    A close is stored as first seen and never replaced: Yahoo restates earlier closes after a rights
    issue without reporting an event, so refetched rows would no longer be the unadjusted ones.
    """
    stored = stored_recent()
    _RECENT.update({code: rows.set_index("Date")[RAW_COLUMNS].astype(float) for code, rows in stored.groupby("Code")})
    if end <= ARCHIVE_END:
        return
    last = year(ARCHIVE_END.year)
    last = last[last["Date"] == pd.Timestamp(ARCHIVE_END)].set_index("Code")
    markets = last["Market"].astype(str).to_dict()
    if (newest := latest_listing(end)) is not None:
        markets |= newest["Market"].to_dict()
    symbols = {code: code + YAHOO_SUFFIX[MARKETS[markets[code]]] for code in codes if code in markets}
    live = set(symbols) & set(last.index if newest is None else newest.index)
    first = ARCHIVE_END + dt.timedelta(days=1)
    held = {code: rows.index[-1].date() for code, rows in _RECENT.items()}
    newest_held = max(held.values(), default=ARCHIVE_END)
    # One window for all, which a share a few sessions behind is in as well. One further behind, or new here, needs its own.
    window = max(first, newest_held - yahoo.OVERLAP)
    starts = {code: first if code not in held else min(window, held[code]) if code in live else window for code in symbols}

    parts: dict[dt.date, list[pd.DataFrame]] = {}
    missing = set(symbols)
    for wait in RETRY_WAITS:
        time.sleep(wait)
        for start in sorted({starts[code] for code in missing}):
            wanted = sorted(code for code in missing if starts[code] == start)
            got = yahoo.daily([symbols[code] for code in wanted], start, end, held={symbols[code]: held[code] for code in wanted if code in held},
                              adjusted=False, actions=True).rename(columns={symbols[c]: c for c in wanted}, level=1)
            if not got.empty:
                served = got["Close"].dropna(axis=1, how="all").columns
                parts.setdefault(start, []).append(got.loc[:, got.columns.get_level_values(1).isin(served)])
                missing -= set(served)
        if len(missing & live) <= MAX_MISSING * len(live):
            break
    else:
        # Half a market on today's prices and half on last week's would corrupt rankings: update all or none.
        print(f"::warning::Yahoo served {len(live - missing)} of {len(live)} Korean tickers; "
              "Korean prices stay at their last stored session", flush=True)
        return

    whole: dict[str, pd.DataFrame] = {}
    for frames in parts.values():
        bars = pd.concat(frames, axis=1).sort_index()
        listings = {day: df for day in bars.index if (df := listing(day.date())) is not None}
        whole |= raw_rows(bars, listings, last["Close"], _RECENT)
    priced = pd.Series([day for code in live & whole.keys() for day in whole[code].index]).value_counts().sort_index()
    thin = [day for day, n in priced.items() if day.date() > newest_held and is_trading_day(day.date(), "KR") and n < (1 - MAX_MISSING) * len(live)]
    if thin:  # the sessions after it wait as well: their base prices follow a close that is not there
        print(f"::warning::only {priced[thin[0]]} of {len(live)} Korean tickers have a price on {thin[0].date()}; "
              "Korean prices stay at the session before", flush=True)
        whole = {code: kept for code, rows in whole.items() if len(kept := rows[rows.index < thin[0]])}
    added = 0
    for code, rows in whole.items():
        before = _RECENT.get(code, rows.iloc[:0])
        added += len(rows.index.difference(before.index))
        _RECENT[code] = pd.concat([before[before.index < rows.index[0]], rows])
    kst = (now or dt.datetime.now(dt.timezone.utc)).astimezone(KST).replace(tzinfo=None)
    kept = pd.concat([rows.assign(Code=code) for code, rows in _RECENT.items()]).rename_axis("Date").reset_index()[["Code", "Date", *RAW_COLUMNS]]
    kept = kept[kept["Date"] + SETTLED_AT <= kst].sort_values(["Date", "Code"], ignore_index=True)
    replace_atomic(lake.MARCAP_CACHE / "recent.csv", lambda fh: kept.to_csv(fh, index=False))
    print(f"KR prices: {added} new rows, {len(symbols) - len(missing)} of {len(symbols)} tickers served", flush=True)


def raw_rows(bars: pd.DataFrame, listings: dict[pd.Timestamp, pd.DataFrame], archive_close: pd.Series,
             stored: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """Yahoo bars (field x code, split-adjusted) -> unadjusted archive-style rows per code, the stored sessions among them.

    A stored session keeps its close and change, and its other fields until Yahoo serves a traded bar of the same close: the
    row may have been built from hours. It also stands for a session the answer lacks: without that day the next one's base
    price would follow a close two sessions old and pass for a corporate action. A code with none starts from `archive_close`,
    its close on the session before the first bar.
    """
    codes = bars["Close"].dropna(axis=1, how="all").columns  # a delisted code comes back without all its fields
    was = {field: pd.DataFrame({code: stored[code][field] for code in codes if code in stored}, dtype=float) for field in RAW_COLUMNS}
    held = was["Close"].set_axis(pd.DatetimeIndex(was["Close"].index))
    days = bars.index.union(held.index[held.index >= bars.index[0]])
    bars = {field: bars[field].reindex(index=days, columns=codes) for field in ("Open", "High", "Low", "Close", "Volume", "Stock Splits")}
    split = bars["Stock Splits"].fillna(0)
    split = split.where(split > 0, 1.0)
    later = split[::-1].cumprod()[::-1].shift(-1, fill_value=1.0)  # splits after the day: undo Yahoo's adjustment
    raw = {field: (bars[field] * later).round() for field in ("Open", "High", "Low", "Close")}
    raw["Volume"] = (bars["Volume"] / later).round()
    through = pd.Series({code: stored[code].index[-1] for code in codes if code in stored}, dtype="datetime64[ns]").reindex(codes)
    earlier = held[held.index < days[0]].ffill()
    previous = archive_close.reindex(codes).astype(float).where(through.isna())  # the session before; NaN when unknown
    known = previous if earlier.empty else previous.fillna(earlier.iloc[-1])     # the last close seen
    close, changes = raw["Close"].copy(), pd.DataFrame(index=days, columns=codes, dtype=float)
    for day in days:
        price, volume = close.loc[day], raw["Volume"].loc[day]
        base = known / split.loc[day]
        krx = listings.get(day)
        if krx is not None:
            official = (krx["Close"] - krx["Changes"]).reindex(codes).astype(float)
            both = official.notna() & previous.notna()
            if both.any() and ((official / previous - 1).abs()[both] < 0.001).mean() < MIN_UNCHANGED_BASE:
                print(f"::warning::KRX listing {day.date()} does not follow the previous session; ignored", flush=True)
                krx = None
        if krx is None:
            price = price.where(~((price / base - 1).abs() > SCALE_LIMIT))
        else:
            # After a missing bar the base price follows a close we do not have, so it says nothing
            # about a corporate action; a code without any history (a new listing) starts from it.
            base = official.where(previous.notna() | known.isna(), base).fillna(base)
            listed, change = krx["Close"].reindex(codes).astype(float), krx["Changes"].reindex(codes).astype(float)
            traded = ((change != 0) & change.notna()) | (krx["Volume"].reindex(codes) > 0)
            # Yahoo repeats the previous close with no volume for a bar it missed, and sometimes serves
            # a bar on the basis of a split that has not happened.
            price = price.where(~((volume == 0) & traded))
            price = price.where(~((price / listed - 1).abs() > SCALE_LIMIT))
            halted = (price.isna() | (volume == 0)) & (change == 0) & ~traded
            price = price.where(~halted, listed)
            raw["Volume"].loc[day] = volume.where(~halted, 0.0)
        past = through >= day
        if past.any():
            price = price.where(~past, held.loc[day].reindex(codes) if day in held.index else np.nan)
        close.loc[day] = price
        changes.loc[day] = price - base.fillna(price)
        previous, known = price, price.fillna(known)
    halted = raw["Volume"] == 0  # the archive carries a halted day as 0 open/high/low
    fields = {**{f: raw[f].mask(halted, 0.0) for f in ("Open", "High", "Low")},
              "Close": close, "Changes": changes, "Volume": raw["Volume"]}
    unseen = np.greater.outer(days.to_numpy(), through.to_numpy()) | through.isna().to_numpy()
    official = (raw["Volume"] > 0) & ((raw["Close"] / close - 1).abs() < 0.001)
    for field in RAW_COLUMNS:
        take = unseen if field == "Changes" else official | unseen
        fields[field] = fields[field].where(take, was[field].reindex(index=days, columns=codes))
    out = {code: pd.DataFrame({f: fields[f][code] for f in RAW_COLUMNS}).dropna(subset=["Close"]) for code in codes}
    return {code: rows for code, rows in out.items() if not rows.empty}


@functools.cache
def _rows(y: int) -> dict[str, tuple[int, int]]:
    """Row range of each code in year(y), which is sorted by code."""
    codes = year(y)["Code"].to_numpy()
    cuts = [0, *(np.flatnonzero(codes[1:] != codes[:-1]) + 1), len(codes)]
    return {codes[a]: (a, b) for a, b in zip(cuts[:-1], cuts[1:])}


def quotes(code: str, start: dt.date, end: dt.date) -> pd.DataFrame:
    """Unadjusted rows for one share, start..end inclusive (empty when it did not trade)."""
    parts = []
    for y in range(start.year, min(end, ARCHIVE_END).year + 1):
        span = _rows(y).get(code)
        if span:
            rows = year(y).iloc[span[0]:span[1]].set_index("Date")
            parts.append(rows.loc[pd.Timestamp(start):pd.Timestamp(end), RAW_COLUMNS])
    if code in _RECENT:
        parts.append(_RECENT[code].loc[pd.Timestamp(start):pd.Timestamp(end)])
    parts = [part for part in parts if not part.empty]
    if not parts:
        return pd.DataFrame(columns=RAW_COLUMNS)
    out = pd.concat(parts)
    out.index.name = "date"
    return out


def _archive(fields: list[str], start: dt.date):
    """Those columns of the archive from `start` on, still to be read: the files are column stores, so polars takes only what is asked."""
    import polars as pl
    return pl.concat([  # the years differ in number and time types
        pl.scan_parquet(lake.MARCAP_CACHE / f"marcap-{y}.parquet")
        .select(pl.col("Code").cast(pl.String), pl.col("Date").cast(pl.Date), pl.col("Market").cast(pl.String), pl.col(fields).cast(pl.Float64))
        for y in range(start.year, ARCHIVE_END.year + 1)]).filter(pl.col("Market").is_in(list(MARKETS)), pl.col("Date") >= start)


@functools.cache
def _held() -> tuple[dict[str, tuple[int, int]], pd.DataFrame]:
    """The unadjusted close and volume of every session of every share, and the rows of each code."""
    import polars as pl
    rows = _archive(["Close", "Volume"], dt.date(ARCHIVE_START, 1, 1)).filter(pl.col("Close") > 0).sort("Code", "Date", maintain_order=True).collect()
    spans = rows.with_row_index("row").group_by("Code").agg(pl.col("row").min(), pl.len())
    frame = pd.DataFrame({name: rows[name].to_numpy() for name in ("Close", "Volume")}, index=pd.DatetimeIndex(rows["Date"].to_numpy(), name="date").as_unit("ns"))
    return {code: (first, first + n) for code, first, n in spans.iter_rows()}, frame


@functools.cache
def _held_recent() -> dict[str, pd.DataFrame]:
    return {code: rows.set_index("Date")[["Close", "Volume"]].astype(float) for code, rows in stored_recent().groupby("Code")}


def held(code: str) -> pd.DataFrame:
    """Every held unadjusted Close and Volume of one share, without a request."""
    spans, rows = _held()
    out, recent = rows.iloc[slice(*spans.get(code, (0, 0)))], _held_recent().get(code)
    return out if recent is None else pd.concat([out, recent[recent["Close"] > 0]]).rename_axis("date")


def closes(code: str) -> pd.Series:
    return held(code)["Close"]


def adjust(raw: pd.DataFrame) -> pd.DataFrame:
    """Raw rows -> open/high/low/close/volume adjusted to the last row's basis, as KRX does. The volume is the value traded over
    the adjusted close, so that price times volume stays the value across a split."""
    if raw.empty:
        return pd.DataFrame(columns=["open", "high", "low", "close", "volume"])
    num = raw[RAW_COLUMNS].apply(pd.to_numeric, errors="coerce")
    base = num["Close"] - num["Changes"]
    ratio = (base / num["Close"].shift(1)).where(lambda r: r > 0, 1.0).fillna(1.0)
    implied_move = (num["Close"] / base - 1).abs()
    ratio = ratio.where(implied_move <= SCALE_LIMIT, 1.0)
    later = ratio[::-1].cumprod()[::-1].shift(-1, fill_value=1.0)  # product of every later day's ratio
    out = num[["Open", "High", "Low", "Close"]].mul(later, axis=0).round(2)
    out.columns = ["open", "high", "low", "close"]
    out["volume"] = num["Volume"] * num["Close"] / out["close"]
    # A halted day carries open/high/low as 0; they stay 0 so silver's halt rule still sees them.
    return out[out["close"] > 0]


def panel(codes: list[str], start: dt.date) -> dict[str, pd.DataFrame]:
    """adjust(quotes(code, start, ARCHIVE_END)) of many shares at once, as sessions by codes: open, high, low, close and volume."""
    import polars as pl
    price = ["Open", "High", "Low", "Close"]
    base = pl.col("Close") - pl.col("Changes")
    ratio = base / pl.col("Close").shift(1).over("Code", order_by="Date")
    sane = (ratio > 0) & ((pl.col("Close") / base - 1).abs() <= SCALE_LIMIT)
    later = pl.col("ratio").cum_prod(reverse=True).shift(-1, fill_value=1.0).over("Code", order_by="Date")
    table = (_archive([*price, "Changes", "Volume"], start)
             .filter(pl.col("Code").is_in(codes))
             .with_columns(ratio=pl.when(sane).then(ratio).otherwise(1.0).fill_null(1.0).fill_nan(1.0))
             .with_columns(later=later, traded=pl.col("Volume") * pl.col("Close"))
             .with_columns((pl.col(price) * pl.col("later")).round(2))
             .filter(pl.col("Close") > 0)
             .select("Code", "Date", *price, (pl.col("traded") / pl.col("Close")).alias("Volume"))
             .collect(engine="streaming"))
    return {name.lower(): frame for name, frame in _wide(table).items()}


def worth(days: pd.DatetimeIndex) -> pd.DataFrame:
    """Market value of every share on `days`: the archive's, then price times shares in the listing of each later day."""
    table = _wide(_archive(["Marcap"], days[0].date()).select("Code", "Date", "Marcap").collect(engine="streaming"))["Marcap"]
    later = {day: found for day in days[days > pd.Timestamp(ARCHIVE_END)] if (found := listing(day.date())) is not None}
    if later:
        table = pd.concat([table, pd.DataFrame({day: (x["Close"] * x["Stocks"]).astype(float) for day, x in later.items()}).T])
    return table.reindex(days)


def _wide(table) -> dict[str, pd.DataFrame]:
    """Sessions by codes for every other column. One look-up of where each row goes, then the columns poured into place:
    far quicker than a pivot each."""
    days, at_day = np.unique(table["Date"].to_numpy(), return_inverse=True)
    shares, at_share = np.unique(table["Code"].to_numpy().astype(str), return_inverse=True)
    out = {}
    for name in table.columns[2:]:
        wide = np.full((len(days), len(shares)), np.nan)
        wide[at_day, at_share] = table[name].to_numpy()
        out[name] = pd.DataFrame(wide, index=pd.DatetimeIndex(days).as_unit("ns"), columns=shares)
    return out


def names(on_or_before: dt.date) -> dict[str, str]:
    """Latest name per code: the newest listing over the archive's final year."""
    df = year(min(on_or_before, ARCHIVE_END).year)
    df = df[df["Date"] <= pd.Timestamp(on_or_before)]
    held = df.groupby("Code", observed=True)["Name"].last().astype(str).to_dict()
    newest = latest_listing(on_or_before) if on_or_before > ARCHIVE_END else None
    return held if newest is None else held | newest["Name"].to_dict()
