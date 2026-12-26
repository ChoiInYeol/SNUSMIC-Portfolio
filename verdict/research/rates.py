"""What borrowed money costs: the central banks' rates by day, what brokers and banks ask on top of them, and the closes of the
funds that borrow for their holders.

A central bank's rate is not what a person pays. QUOTES is what stood on the pages of brokers and banks on the day they were
read; the points added to a benchmark (ON_TOP) come from it, and one that nobody publishes is marked as assumed.
"""
from __future__ import annotations

import contextlib
import datetime as dt
import html
import io
import json
import re
import zipfile
from collections.abc import Iterator

import pandas as pd

from verdict.backtest.config import CASH_YIELD_ANNUAL
from verdict.prices import indices, yahoo
from verdict.research import sources
from verdict.research.manifest import SOURCES, plan

AS_OF = plan()["as_of"]
FED = "https://markets.newyorkfed.org/api/rates"
ASKED = {"rates/sofr.json": f"{FED}/secured/sofr/search.json?startDate=2018-04-01&endDate={AS_OF}",
         "rates/effr.json": f"{FED}/unsecured/effr/search.json?startDate=2005-12-01&endDate=2018-04-10",
         "rates/bok_base_rate.html": "https://www.bok.or.kr/portal/singl/baseRate/list.do?dataSeCd=01&menuNo=200643"}
MARKETS = {"미국 1926년부터": "F-F_Research_Data_Factors", "유럽 1990년부터": "Europe_3_Factors", "아시아(일본 제외) 1990년부터": "Asia_Pacific_ex_Japan_3_Factors", "일본 1990년부터": "Japan_3_Factors"}
ASKED |= {f"markets/{name}.zip": f"https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/{name}_CSV.zip" for name in MARKETS.values()}
CLOSES, FUNDS = SOURCES / "funds" / "closes.csv", ("QQQ", "QLD", "TQQQ", "SPY")
FUND_FEE = 0.0095  # a year: QLD (fact sheet of 2026-03-31) and, for most of its years, TQQQ, which asks 0.78% since the autumn of 2026
IDLE = CASH_YIELD_ANNUAL  # what won outside the market earn a year

# Points over the benchmark. won: the ten brokers' mean of 9.38% over their base of about 2.8%. dollar: Interactive Brokers, up to
# 100,000 dollars. futures: assumed; the June 2026 roll of the S&P 500's futures cost 0.81 over SOFR, the dearest since 2007 (CME).
ON_TOP = {"won": 6.6, "dollar": 1.5, "futures": 0.5}
QUOTES = [  # who, for what, % a year from, to, as of, page
    ("국내 대형 증권사 10곳", "신용융자 90일 초과, 비대면 계좌. 평균 9.38%", 9.10, 9.60, "2026-05-11", "https://mobile.newsis.com/view/NISX20260511_0003623717"),
    ("미래에셋증권", "신용융자 7일 이내 5.9%, 16~30일 8.2%, 91일 이상 9.5%. 담보비율 140%, 부족하면 다음 영업일까지 채우고 이틀 뒤 강제 매도", 5.90, 9.50, "2026-11-30", "https://securities.miraeasset.com/hki/hki3035/n01.do"),
    ("유안타증권", "미국 주식 담보대출(S&P 500 종목만, 원화로 빌림). 담보비율 150%, 평가액의 40~55%까지", 7.75, 10.45, "2026-12-26에 읽음", "https://www.myasset.com/myasset/static/bank/creditloan/BA_0302003_P1T5.jsp"),
    ("한화투자증권", "담보대출 30일 이내 6.9%, 90일 이내 7.9%, 91일 이상 8.9%. 미국 주식은 500종목, 담보비율 150%", 6.90, 8.90, "2025-11 기준금리", "https://www.hanwhawm.com/static/bank/loan/IB310_2t.htm"),
    ("4대 은행", "신용대출. 국민은행은 일반 1억 원, 마이너스통장 5천만 원까지(2026-06)", 4.01, 5.38, "2026-02-13", "https://www.newsis.com/view/NISX20260612_0003667143"),
    ("인터랙티브브로커스", "달러 신용 10만 달러까지(기준금리 + 1.5%p). 국내 거주 개인은 외화증권을 국내 증권사를 거쳐 사야 해 그대로 쓰기 어렵다", 5.64, 5.64, "2026-12-26에 읽음", "https://www.interactivebrokers.com/en/trading/margin-rates.php"),
    ("인터랙티브브로커스", "원화 신용(기준금리 + 3.5%p)", 7.202, 7.202, "2026-12-26에 읽음", "https://www.interactivebrokers.com/en/trading/margin-rates.php")]


def fetch() -> Iterator[str]:
    """Asked once: later runs read what was kept. Yahoo's closes hold every distribution, and nothing of them goes into the data lake."""
    for name, url in ASKED.items():
        body = sources.get(url, name)
        yield f"금리  {name}  {len(body or b''):,} 바이트"
    if not CLOSES.exists():
        bars = yahoo.daily(list(FUNDS), dt.date(2005, 12, 1), dt.date.fromisoformat(AS_OF), adjusted=True)["Close"][list(FUNDS)]
        CLOSES.parent.mkdir(parents=True, exist_ok=True)
        sources.keep(CLOSES, bars.rename_axis("date").to_csv(float_format="%.8f").encode())
    yield f"펀드  {', '.join(f'{name} {s.first_valid_index():%Y-%m-%d}부터' for name, s in closes().items())}"


def closes() -> pd.DataFrame:
    """In dollars, distributions reinvested, to the plan's last day."""
    return pd.read_csv(io.BytesIO(_kept("funds/closes.csv")), index_col="date", parse_dates=True)[:AS_OF]


def market(name: str) -> pd.DataFrame:
    """What each month added to a dollar in a whole market, dividends in, and in one-month bills (Kenneth French's library)."""
    with zipfile.ZipFile(io.BytesIO(_kept(f"markets/{MARKETS[name]}.zip"))) as packed:
        text = packed.read(packed.namelist()[0]).decode("latin-1")
    months = re.findall(r"^\s*(\d{6})\s*,\s*([-\d.]+)\s*,[^,]+,[^,]+,\s*([-\d.]+)\s*$", text, re.MULTILINE)  # month, market less bills, two other sums, bills; -99.99 is a gap
    table = pd.DataFrame([[float(over) + float(bills), float(bills)] for _, over, bills in months], pd.PeriodIndex([m for m, *_ in months], freq="M"), ["market", "bills"])
    if table["bills"].min() < -1 or (table["market"] - table["bills"]).min() < -99 or len(pd.period_range(table.index[0], table.index[-1])) != len(table):
        raise ValueError(f"{name}: a month is missing")
    return table / 100


def _kept(name: str) -> bytes:
    if not (SOURCES / name).exists():
        raise SystemExit("금리와 펀드 자료가 없습니다. 먼저 uv run va research fetch 를 실행하세요")
    return (SOURCES / name).read_bytes()


def overnight() -> pd.Series:
    """% a year for dollars overnight, by the day it was lent: SOFR, and before April 2018 the effective federal funds rate."""
    days = {row["effectiveDate"]: row["percentRate"] for name in ("rates/effr.json", "rates/sofr.json") for row in json.loads(_kept(name))["refRates"]}
    return pd.Series(days, dtype=float).rename(pd.Timestamp).sort_index()


def base() -> pd.Series:
    """The Bank of Korea's base rate in %, by the day it changed (its own table)."""
    text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", _kept("rates/bok_base_rate.html").decode("utf-8", "replace"))))
    found = re.findall(r"((?:19|20)\d\d) (\d\d)월 (\d\d)일 (\d+\.\d\d)", text)
    return pd.Series({pd.Timestamp(f"{y}-{m}-{d}"): float(rate) for y, m, d, rate in found}).sort_index()


def loans(days: pd.DatetimeIndex) -> pd.DataFrame:
    """What the nights after each of `days` cost, as a part of the loan a year of 365 days. New York states a day's rate the next morning,
    so a lender goes by the day before; dollars are reckoned on a year of 360 days. Seoul's decision counts from its day."""
    dollar = overnight().rename(lambda day: day + pd.Timedelta(days=1))
    known = {"won": base(), "dollar": dollar, "futures": dollar}
    year = {"won": 1.0, "dollar": 365 / 360, "futures": 365 / 360}
    return pd.DataFrame({name: (on(days, rate) + ON_TOP[name]) / 100 * year[name] for name, rate in known.items()})


def on(days: pd.DatetimeIndex, series: pd.Series) -> pd.Series:
    """The last value known on each day."""
    return series.reindex(series.index.union(days)).ffill()[days]


@contextlib.contextmanager
def as_stored() -> Iterator[None]:
    """The repository's index readers as on the plan's last day: no later session is asked for, so nothing is downloaded or written."""
    now = indices.closed_bar_end
    indices.closed_bar_end = lambda market: dt.date.fromisoformat(AS_OF)
    try:
        yield
    finally:
        indices.closed_bar_end = now


def usdkrw() -> pd.Series:
    with as_stored():
        return indices.load_usdkrw().dropna()
