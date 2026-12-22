# -*- coding: utf-8 -*-
"""Human names and rule summaries for every published strategy and club.

The backtest writes keys and numbers; this module is the one place that says what a key means.
export_web.py fails when the backtest produces a strategy key that is missing here.
"""
from __future__ import annotations

# The funds held while an index does not trend up (index_trend.PARKED), as a reader knows them.
PARKED: dict[str, str] = {"SPY": "미국 주식", "TLT": "미국 장기채", "IEF": "미국 중기채", "GLD": "금", "DBC": "원자재"}

CLUBS: dict[str, str] = {
    "smic": "서울대 SMIC",
    "yig": "연세대 YIG",
    "star": "성균관대 STAR",
    "kuvic": "고려대 KUVIC",
    "ewha": "이화여대 EIA",
    "voera": "홍익대 Voera",
}

INDEXES: dict[str, str] = {"KOSPI200": "코스피 200", "KOSDAQ150": "코스닥 150"}

BENCHMARKS: dict[str, str] = {"NASDAQ100": "나스닥 100", "SP500": "S&P 500", "KOSPI200": "코스피 200",
                              "US_TOP10": "미국 시총 상위 10", "KR_TOP10": "한국 시총 상위 10"}

# key: (name, family, rule summary)
STRATEGIES: dict[str, tuple[str, str, str]] = {
    "W_allweather_chandelier": ("추세추종 + 4자산 균등", "추세추종", "매수 리포트가 나오면 다음 거래일 시가에 매수하고, 트레일링 스탑으로 매도합니다. 대기자금은 금, 나스닥, S&P 500, 코스피에 25%씩 투자합니다."),
    "S_msharpe": ("최대 샤프", "비중 최적화", "리포트 종목을 샤프 비율이 가장 높은 비중으로 매달 리밸런싱합니다. 종목당 최대 15%입니다."),
}

FAMILIES = ("추세추종", "비중 최적화")

# Monthly relative-strength portfolios (scripts/naver_backtest.py RULES): name, what it holds
RS_RULES: dict[str, tuple[str, str]] = {
    "rs": ("RS 상위", "RS 상위 20종목"),
    "trend": ("RS + 추세", "RS 80 이상, 50일선과 200일선 위. 지수가 200일선 아래면 현금"),
    "industry": ("주도 업종", "주도 업종 4개에서 RS 상위 5종목씩"),
    "high": ("52주 신고가 근접", "52주 최고가의 95% 이상 중 RS 상위 20종목"),
    "pullback": ("눌림목", "RS 80 이상 중 1개월 수익률 하위 20종목"),
    "improving": ("RS 급상승", "RS 50 이상 중 1개월 RS 상승 폭 상위 20종목"),
    "weak": ("RS 하위", "비교용. RS 하위 20종목"),
    "equal": ("전 종목 동일 비중", "비교 기준. 거래대금 상위 300종목까지 동일 비중"),
}

# Retired strategies that the parameter tests still show, as the evidence for retiring them.
RETIRED: dict[str, str] = {"B_36mo": "36개월 보유 (제외)"}
