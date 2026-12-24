"""Dates and rates every backtest shares."""
from __future__ import annotations

import datetime as dt

SIM_START = dt.date(2020, 1, 1)  # before 2020 there are too few reports to trade on

# 현금 이자 — 일복리, 252 거래일 기준
CASH_YIELD_ANNUAL = 0.03    # 유휴 현금 수익률 (한국 MMF/단기채 ETF 2020-26 평균 프록시, 가정)
CASH_YIELD_DAILY = (1 + CASH_YIELD_ANNUAL) ** (1 / 252) - 1
