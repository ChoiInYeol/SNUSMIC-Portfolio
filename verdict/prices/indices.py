"""Daily closes of the comparison indices and of the dollar (data/silver/prices/IDX_*.csv).

The price step brings them up to date; every later step finds them current and downloads nothing.
"""
from __future__ import annotations

import datetime as dt
import functools

import pandas as pd

from verdict import lake
from verdict.prices.clock import closed_bar_end
from verdict.prices.store import record_raw_prices, write_silver_prices


@functools.cache
def with_dividends(symbol: str) -> pd.Series:
    """Closes with dividends reinvested, downloaded whole: appended pieces would not share one basis."""
    import yfinance as yf

    raw = yf.download(symbol, start="2006-01-01", auto_adjust=True, progress=False, threads=False)
    if raw.empty:
        raise RuntimeError(f"Yahoo returned nothing for {symbol}")
    record_raw_prices("yfinance", f"IDX_{symbol}", raw, library="yfinance", request={"ticker": symbol, "start": "2006-01-01", "adjusted": True})
    close = raw["Close"]
    close = (close.iloc[:, 0] if isinstance(close, pd.DataFrame) else close).dropna()
    close.index = pd.to_datetime(close.index).tz_localize(None)
    return close


def _index_close(frame: pd.DataFrame, name: str, end: dt.date) -> pd.Series:
    if frame.empty or (end - frame.index[-1].date()).days > 10:
        raise RuntimeError(f"benchmark {name} is stale after refresh (requested through {end})")
    return frame["close"].sort_index()


def fetch_yahoo_index(ticker: str, cache_name: str) -> pd.Series:
    """yfinance로 지수 종가 다운로드, silver 시세(PRICE_DIR)에 캐시. 원본 응답은 bronze에 기록."""
    cache_path = lake.SILVER_PRICES / f"IDX_{cache_name}.csv"
    end = closed_bar_end("KR" if ticker == "^KS11" or ticker.endswith(".KS") else "FX" if cache_name == "USDKRW" else "US")
    exclusive_end = (end + dt.timedelta(days=1)).isoformat()
    if cache_path.exists():
        df = pd.read_csv(cache_path, index_col=0, parse_dates=True)
        df = df.loc[df.index <= pd.Timestamp(end)]
        if not df.empty:
            last_date = df.index[-1].date()
            if last_date >= end:
                return _index_close(df, cache_name, end)
            start_upd = last_date + dt.timedelta(days=1)
            import yfinance as yf  # only when a download is due (0.4s import)
            raw = yf.download(ticker, start=start_upd.isoformat(), end=exclusive_end, progress=False, auto_adjust=True, threads=False)
            record_raw_prices("yfinance", f"IDX_{cache_name}", raw, library="yfinance",
                              request={"ticker": ticker, "start": start_upd.isoformat(), "end": end.isoformat(), "adjusted": True})
            if not raw.empty:
                raw.index = pd.to_datetime(raw.index)
                if isinstance(raw.columns, pd.MultiIndex):
                    raw.columns = [c[0].lower() for c in raw.columns]
                else:
                    raw.columns = [c.lower() for c in raw.columns]
                if "close" in raw.columns:
                    combined = write_silver_prices(f"IDX_{cache_name}", pd.concat([df, raw[["close"]]]), out_dir=lake.SILVER_PRICES)
                    return _index_close(combined, cache_name, end)
            return _index_close(df, cache_name, end)

    import yfinance as yf
    raw = yf.download(ticker, start="2007-01-01", end=exclusive_end, progress=False, auto_adjust=True, threads=False)
    record_raw_prices("yfinance", f"IDX_{cache_name}", raw, library="yfinance",
                      request={"ticker": ticker, "start": "2007-01-01", "end": end.isoformat(), "adjusted": True})
    if raw.empty:
        raise RuntimeError(f"yfinance returned empty data for {ticker}")
    raw.index = pd.to_datetime(raw.index)
    if isinstance(raw.columns, pd.MultiIndex):
        raw.columns = [c[0].lower() for c in raw.columns]
    else:
        raw.columns = [c.lower() for c in raw.columns]
    out = write_silver_prices(f"IDX_{cache_name}", raw[["close"]], out_dir=lake.SILVER_PRICES)
    return _index_close(out, cache_name, end)


def load_kospi() -> pd.Series:
    # CI 콜드스타트(빈 캐시)에서도 동작하도록 파일이 없으면 yfinance로 받아 캐시한다
    return fetch_yahoo_index("^KS11", "KOSPI")


def load_sp500() -> pd.Series:
    return fetch_yahoo_index("^GSPC", "US")


def load_nasdaq() -> pd.Series:
    return fetch_yahoo_index("^IXIC", "NASDAQ")


def load_gld() -> pd.Series:
    return fetch_yahoo_index("GLD", "GLD")


# Total-return benchmarks. Strategies hold adjusted prices, so buy-and-hold comparisons use
# series that reinvest dividends. Regime filters and parking keep the price indices above.
KOSPI_TR_ETF = "359210.KS"  # KODEX 코스피TR: tracks the KOSPI total-return index, listed 2020-07-21
KOSPI_TR_LISTED_BY = dt.date(2020, 8, 1)
# Before that: what KODEX 200 (069500) paid out, in % of its price on the day it went ex (Yahoo; nothing on record before
# 2009). The KOSPI's own dividends are not published as a series; the 200 stand in for it.
KOSPI_PAID = {
    "2009-04-29": 1.19, "2009-07-30": 0.25, "2010-04-29": 1.32, "2010-07-29": 0.22, "2011-04-28": 1.36,
    "2011-07-28": 0.18, "2012-04-27": 1.18, "2012-07-30": 0.08, "2013-04-29": 0.78, "2013-07-30": 0.12,
    "2014-04-29": 0.92, "2015-04-29": 1.19, "2016-04-28": 1.84, "2017-04-27": 1.66, "2017-07-28": 0.31,
    "2017-10-30": 0.09, "2018-04-27": 1.45, "2018-07-30": 0.22, "2018-10-30": 0.31, "2019-04-29": 1.65,
    "2019-07-30": 0.22, "2019-10-30": 0.25, "2020-01-30": 0.17, "2020-04-28": 1.67,
}


def load_kospi_total_return() -> pd.Series:
    """KOSPI with dividends reinvested: the TR ETF, extended back with the price index and KOSPI_PAID before its listing."""
    etf = fetch_yahoo_index(KOSPI_TR_ETF, "KOSPI_TR")
    if etf.index[0].date() > KOSPI_TR_LISTED_BY:
        raise RuntimeError(f"KOSPI TR history is truncated: starts {etf.index[0].date()}")
    price = load_kospi()
    before = price.loc[price.index < etf.index[0]]
    if before.empty:
        return etf
    paid = pd.Series(KOSPI_PAID).rename(pd.Timestamp)
    before = before * [float((1 + paid[paid.index <= day] / 100).prod()) for day in before.index]
    anchor = float(price.loc[:etf.index[0]].iloc[-1]) * float((1 + paid / 100).prod())
    return pd.concat([before * (float(etf.iloc[0]) / anchor), etf]).sort_index()


def load_sp500_total_return() -> pd.Series:
    return fetch_yahoo_index("^SP500TR", "US_TR")


def load_nasdaq_total_return() -> pd.Series:
    return fetch_yahoo_index("^XCMP", "NASDAQ_TR")


def load_kosdaq150_fund() -> pd.Series:
    return fetch_yahoo_index("229200.KS", "KODEX150")


def load_usdkrw() -> pd.Series:
    """USDKRW 일별 환율 로드. KRW=X yfinance 심볼, silver IDX_USDKRW.csv 캐시."""
    return fetch_yahoo_index("KRW=X", "USDKRW")
