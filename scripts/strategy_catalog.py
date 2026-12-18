# -*- coding: utf-8 -*-
"""Human names and rule summaries for every published strategy and club.

The backtest writes keys and numbers; this module is the one place that says what a key means.
export_web.py fails when the backtest produces a strategy key that is missing here.
"""
from __future__ import annotations

CLUBS: dict[str, str] = {
    "smic": "서울대 SMIC",
    "yig": "연세대 YIG",
    "star": "성균관대 STAR",
    "kuvic": "고려대 KUVIC",
    "ewha": "이화여대 EIA",
    "voera": "홍익대 Voera",
}

BENCHMARKS: dict[str, str] = {"NASDAQ100": "나스닥 100", "SP500": "S&P 500", "KOSPI200": "코스피 200",
                              "US_TOP10": "미국 시총 상위 10", "KR_TOP10": "한국 시총 상위 10"}

# key: (name, family, rule summary)
STRATEGIES: dict[str, tuple[str, str, str]] = {
    "W_allweather_chandelier": ("W. 올웨더 파킹 샹들리에", "추세형", "리포트 종목을 다음 시가에 사서 샹들리에 트레일링 스탑으로 판다. ATR 기간, 배수, 최대 종목 수는 2020~23년 데이터로 한 번 골라 고정했다. 빈 슬롯 현금은 올웨더 바스켓(GLD, NASDAQ, S&P 500, KOSPI 각 25%, 분기 리밸런스)에 상시 파킹."),
    "S_msharpe": ("S-b. 최대 샤프", "배분형", "Ledoit-Wolf 공분산, 종목당 15% 상한. 월간 리밸런스."),
}

FAMILIES = ("추세형", "배분형")

# Retired strategies that the parameter tests still show, as the evidence for retiring them.
RETIRED: dict[str, str] = {"B_36mo": "B. 36개월 보유 (폐기)"}
