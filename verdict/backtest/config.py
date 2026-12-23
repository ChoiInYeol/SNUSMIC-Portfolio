from __future__ import annotations

import datetime as dt

from verdict import lake

PRICE_DIR = lake.SILVER_PRICES
REPORT_PERFORMANCE_CSV = lake.GOLD_REPORT_PERFORMANCE
OUT_PATH = lake.GOLD_BACKTEST
TRADES_DIR = lake.GOLD_STRATEGY_TRADES  # {strategy_key}.csv

# Universe filter — reports from 2019-07 onwards feed the signal queue
UNIVERSE_START = dt.date(2019, 7, 1)
# Simulation starts 2020-01-01: report pool too thin before this date
SIM_START = dt.date(2020, 1, 1)

# Common params
ATR_PERIOD = 42
MAX_POSITIONS = 20
POSITION_WEIGHT = 0.05
# Frozen when the funded account opened (its Bronze records it). Backtests use backtest/costs.py.
ACCOUNT_COST_PER_SIDE = 0.003
REGIME_MA = 200

# Literature-grounded, fixed parameters (no grid search)

# v18: 현금 이자 / 차입 비용 — 모두 일복리, 252 거래일 기준
CASH_YIELD_ANNUAL = 0.03    # 유휴 현금 수익률 (한국 MMF/단기채 ETF 2020-26 평균 프록시, 가정)
CASH_YIELD_DAILY = (1 + CASH_YIELD_ANNUAL) ** (1 / 252) - 1

# DCA params
DCA_INITIAL = 10_000_000
DCA_BASE_MONTHLY = 1_000_000
DCA_STEP = 1_000_000
DCA_STEP_MONTHS = 24

# In-sample / out-of-sample split
IS_END = dt.date(2023, 12, 31)
OOS_START = dt.date(2024, 1, 1)
