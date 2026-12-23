"""Dates, sizes and saving plans every strategy backtest shares."""
from __future__ import annotations

import datetime as dt

# Reports from 2019-07 on feed the signals; before 2020 there are too few of them to trade on.
UNIVERSE_START = dt.date(2019, 7, 1)
SIM_START = dt.date(2020, 1, 1)
START_CAPITAL = 100_000_000  # KRW, for every strategy

ATR_PERIOD = 42
MAX_POSITIONS = 20
POSITION_WEIGHT = 0.05
# Frozen when the funded account opened (its Bronze records it). Backtests use backtest/costs.py.
ACCOUNT_COST_PER_SIDE = 0.003

# 현금 이자 / 차입 비용 — 모두 일복리, 252 거래일 기준
CASH_YIELD_ANNUAL = 0.03    # 유휴 현금 수익률 (한국 MMF/단기채 ETF 2020-26 평균 프록시, 가정)
CASH_YIELD_DAILY = (1 + CASH_YIELD_ANNUAL) ** (1 / 252) - 1

# 비교용 적립식: 첫 납입, 매월 납입, 2년마다 늘리는 금액
DCA_INITIAL = 10_000_000
DCA_BASE_MONTHLY = 1_000_000
DCA_STEP = 1_000_000
DCA_STEP_MONTHS = 24

# In-sample / out-of-sample split
IS_END = dt.date(2023, 12, 31)
OOS_START = dt.date(2024, 1, 1)
