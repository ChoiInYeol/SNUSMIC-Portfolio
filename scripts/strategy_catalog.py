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
    "B_36mo": ("B. 36개월 보유", "보유형", "진입 후 36개월 보유."),
    "C_narrative": ("C. 내러티브 홀드", "보유형", "월말 종가가 200일선과 진입가를 모두 밑돌 때만 청산 (Faber 2007)."),
    "F_momentum_narrative": ("F. 모멘텀 필터", "보유형", "200일선 위에서만 진입, 청산은 C 규칙."),
    "D_chandelier": ("D. 샹들리에", "추세형", "ATR(42)×5 트레일링 스탑. 신고가마다 스탑을 올리고 내리지 않음."),
    "D+_chandelier_optuna": ("D+. 샹들리에 (Optuna)", "추세형", "D의 ATR 기간, 배수, 최대 종목 수를 in-sample 2-폴드로 최적화."),
    "P_deepbuy_chandelier": ("P. 딥바이 샹들리에", "추세형", "20% 이상 하락 후 진입, 10% 더 빠지면 한 번 추가 매수, ATR 트레일링 스탑으로 청산."),
    "W_allweather_chandelier": ("W. 올웨더 파킹 샹들리에", "추세형", "D+ 규칙에 빈 슬롯 현금을 올웨더 바스켓(GLD, NASDAQ, S&P 500, KOSPI 각 25%, 분기 리밸런스)에 상시 파킹."),
    "S_msharpe": ("S-b. 최대 샤프", "배분형", "Ledoit-Wolf 공분산, 종목당 15% 상한. 월간 리밸런스."),
}

FAMILIES = ("추세형", "보유형", "배분형")
