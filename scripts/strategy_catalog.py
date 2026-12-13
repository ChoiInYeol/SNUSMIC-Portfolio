# -*- coding: utf-8 -*-
"""Human names and rule summaries for every backtested strategy and club.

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
    "A_12mo": ("A. 12개월 보유", "보유형", "진입 후 12개월 고정 보유. 가장 단순한 기준선."),
    "B_36mo": ("B. 36개월 보유", "보유형", "진입 후 36개월 보유."),
    "C_narrative": ("C. 내러티브 홀드", "보유형", "월말 종가가 200일선과 진입가를 모두 밑돌 때만 청산 (Faber 2007)."),
    "E_half_runner": ("E. 절반 익절 + 러너", "보유형", "목표가 도달 시 절반 익절, 나머지는 C 규칙으로 보유."),
    "F_momentum_narrative": ("F. 모멘텀 필터", "보유형", "200일선 위에서만 진입, 청산은 C 규칙."),
    "G_dip_buy": ("G. 딥바이", "보유형", "발간일 종가 대비 20% 이상 하락하면 6개월 안에 매수. 목표가, +50%, 12개월, ATR×3 스탑 중 먼저 닿는 쪽에서 청산."),
    "N_52w_high": ("N. 52주 고가 근접", "보유형", "발간일 종가가 52주 고가의 85% 이상이면 진입, 월말 70% 아래면 청산 (George & Hwang 2004)."),
    "D_chandelier": ("D. 샹들리에", "추세형", "ATR(42)×5 트레일링 스탑. 신고가마다 스탑을 올리고 내리지 않음."),
    "D+_chandelier_optuna": ("D+. 샹들리에 (Optuna)", "추세형", "D의 ATR 기간, 배수, 최대 종목 수를 in-sample 2-폴드로 최적화."),
    "H_minervini": ("H. 미너비니 템플릿", "추세형", "종가 > 50일 > 150일 > 200일선, 52주 고가의 70% 이상일 때 진입. 주간 종가가 50일선 아래면 청산."),
    "I_supertrend": ("I. 슈퍼트렌드", "추세형", "Supertrend(10, 3)가 상승이면 진입, 하락 전환 시 청산."),
    "K_rr_trend": ("K. R:R 2.5 추세추종", "추세형", "스탑 1×ATR(20). +2.5R에서 절반 익절, 나머지는 ATR×3 트레일. 최대 10종목."),
    "O_mtt_alpha16": ("O. MTT (alpha16)", "추세형", "RS 백분위와 미너비니 5조건 필터. 신호일 종가로 판단, 다음 날 시가 체결. KRX용 파라미터를 그대로 사용."),
    "P_deepbuy_chandelier": ("P. 딥바이 샹들리에", "추세형", "20% 이상 하락 후 진입, 10% 더 빠지면 한 번 추가 매수, ATR 트레일링 스탑으로 청산."),
    "Q_kangto_trend": ("Q. 깡토 추세추종", "추세형", "KOSPI 신호등, 60일 고가 돌파, 거래량 1.5배 조건으로 진입. 스탑 -8%, +3R 절반 익절."),
    "T_kospi_core_chandelier": ("T. KOSPI 파킹 샹들리에", "추세형", "D+ 규칙에 빈 슬롯 현금을 KOSPI(KODEX 200)에 상시 파킹."),
    "T-_kospi_core_regime": ("T-. KOSPI 파킹 + 레짐", "추세형", "T와 같되 KOSPI가 200일선 아래면 파킹 대신 연 3% 현금 이자."),
    "W_allweather_chandelier": ("W. 올웨더 파킹 샹들리에", "추세형", "D+ 규칙에 빈 슬롯 현금을 올웨더 바스켓(GLD, NASDAQ, S&P 500, KOSPI 각 25%, 분기 리밸런스)에 상시 파킹."),
    "U_chandelier_scaleout": ("U. 과열 스케일아웃", "추세형", "T-와 같되 50일선 대비 ATR 확장이 8배를 넘으면 절반, 12배를 넘으면 나머지 익절."),
    "J_core_satellite": ("J. 코어-새틀라이트", "오버레이", "D 위에 80% 코어, 20% 현금. KOSPI가 15% 빠지면 120%까지 차입 (연 6%)."),
    "R_kelly_chandelier": ("R. 켈리 샹들리에", "오버레이", "D+ 규칙에 최근 40거래 기준 하프 켈리 비중 (상한 25%, 하한 1%)."),
    "S_hrp": ("S-a. HRP", "배분형", "상관 거리 클러스터링 후 역분산 재귀 분할. 월간 리밸런스."),
    "S_msharpe": ("S-b. 최대 샤프", "배분형", "Ledoit-Wolf 공분산, 종목당 15% 상한. 월간 리밸런스."),
    "S_mincvar": ("S-c. 최소 CVaR", "배분형", "95% CVaR 최소화 LP, 종목당 15% 상한. 월간 리밸런스."),
    "V_spo": ("V-a. SPO+", "회귀형", "선형 예측을 SPO+ 손실로 학습해 상한 심플렉스 LP로 월간 배분 (Elmachtoub & Grigas 2022)."),
    "V_ls": ("V-b. 최소제곱 대조군", "회귀형", "V-a와 같은 파이프라인에 최소제곱 손실. SPO+ 효과만 떼어 보는 대조군."),
}

FAMILIES = ("추세형", "보유형", "오버레이", "배분형", "회귀형")
