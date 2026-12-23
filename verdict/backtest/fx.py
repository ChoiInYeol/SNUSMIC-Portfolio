"""Won per unit of a market's currency, from the one USDKRW series a run sets at its start.

Read `fx.usdkrw` through the module: a copied import would keep the value it had before `set_usdkrw`.
"""
from __future__ import annotations

import datetime as dt
import math

import pandas as pd

from verdict.backtest.frames import asof_raw

# ── FX layer (v19) ────────────────────────────────────────────────────────────
# usdkrw: 1 USD → KRW 일별 환율 시리즈. main()에서 set_usdkrw()로 주입.
# KR 자산: fx = 1.0 (원화 기준 그대로).
# US 자산: fx = 해당 거래일 USDKRW 환율. 부재 시 전일 ffill, 최종 fallback 1300.
usdkrw: pd.Series | None = None
FALLBACK = 1300.0


def set_usdkrw(series: pd.Series) -> None:
    """main()에서 USDKRW 시리즈를 주입. 전역 ffill 적용."""
    global usdkrw
    usdkrw = series.ffill()


def rate(market: str, day: dt.date) -> float:
    """Return USDKRW rate for US market, 1.0 for KR."""
    if market != "US":
        return 1.0
    if usdkrw is None:
        return FALLBACK
    val = asof_raw(usdkrw, pd.Timestamp(day))
    if math.isnan(val) or val <= 0:
        return FALLBACK
    return val
