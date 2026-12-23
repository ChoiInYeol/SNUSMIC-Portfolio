# -*- coding: utf-8 -*-
"""Human names and rule summaries for every published strategy and club.

The backtest writes keys and numbers; this module is the one place that says what a key means.
export_web.py fails when the backtest produces a strategy key that is missing here.
"""
from __future__ import annotations

# The funds held while an index does not trend up (backtest/allweather.py), as a reader knows them.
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

# The alpha factory's parts (strategies/combo-*.toml) as a reader knows them: (group, {value as written: name}).
RS_SCORE = "0.4 * change(close, 63) + 0.2 * change(close, 126) + 0.2 * change(close, 189) + 0.2 * change(close, 252)"
FACTORY_PARTS: dict[str, tuple[str, dict[str, str]]] = {
    "signal.score": ("고르는 기준", {RS_SCORE: "RS", "change(delay(close, 21), 231)": "12개월 모멘텀 (최근 1개월 제외)", "close / max(high, 252)": "52주 신고가 근접",
                                "change(close, 120) / std(change(close, 1), 120)": "변동성 대비 6개월 수익률", "-report_age": "최신 리포트", "report_upside": "제시 상승여력",
                                "-std(change(close, 1), 120)": "저변동성", "-change(close, 21)": "1개월 하락", "-max(change(close, 1), 21)": "급등 이력 없음"}),
    "rebalance": ("교체 주기", {"daily": "매일", "weekly": "매주", "monthly": "매월", "quarterly": "분기"}),
    "filters.reported": ("종목 조건", {"True": "18개월 안에 매수 리포트"}),
    "filters.above_50": ("종목 조건", {"True": "50일선 위"}),
    "filters.above_200": ("종목 조건", {"True": "200일선 위"}),
    "filters.aligned": ("종목 조건", {"True": "이평선 정배열 (50 > 150 > 200일)"}),
    "filters.near_high": ("종목 조건", {"True": "52주 최고가의 85% 이상"}),
    "filters.rsi": ("종목 조건", {"True": "RSI(14) 50 초과"}),
    "filters.macd": ("종목 조건", {"True": "MACD 상승"}),
    "filters.volume": ("종목 조건", {"True": "거래대금 증가"}),
    "filters.calm": ("종목 조건", {"True": "변동성 상위 20% 제외"}),
    "market.on": ("시장 조건", {"False": "조건 없음", "index > mean(index, 100)": "지수 100일선 위", "index > mean(index, 200)": "지수 200일선 위",
                              "mean(index, 50) > mean(index, 200)": "지수 50일선 > 200일선", "index > delay(index, 252)": "지수 12개월 상승"}),
    "portfolio.hold": ("종목 수", {"5": "5종목", "10": "10종목", "20": "20종목", "30": "30종목"}),
    "portfolio.weight": ("비중", {"equal": "동일 비중", "1 / std(change(close, 1), 60)": "변동성 반비례"}),
    "exit.stop": ("손절", {"0.08": "-8%", "0.15": "-15%", "0.25": "-25%", "False": "없음"}),
    "exit.trail": ("트레일링 스탑", {"4.0": "ATR 4배", "5.75": "ATR 5.75배", "7.5": "ATR 7.5배", "False": "없음"}),
    "exit.when": ("추세 이탈 매도", {"close < mean(close, 50)": "50일선 이탈", "close < mean(close, 100)": "100일선 이탈", "close < mean(close, 200)": "200일선 이탈", "False": "없음"}),
    "exit.refill": ("빈자리", {"True": "바로 채움", "False": "다음 교체일까지 둠"}),
}

# The axes of strategies/report-signals.toml: name, and what each value is called.
_WAYS_OUT = {"hold": "그대로 보유", "target": "목표가에 매도", "trend": "200일선 이탈 시 매도"}
_SWITCH = {"0": "안 봄", "1": "봄"}
SIGNAL_AXES: dict[str, tuple[str, dict[str, str]]] = {
    "rs": ("RS", _SWITCH), "upside": ("목표가까지 남은 폭", _SWITCH), "fresh": ("최근 발표", _SWITCH), "count": ("1년간 리포트 수", _SWITCH), "high": ("52주 최고가 근접", _SWITCH), "volume": ("거래대금 증가", _SWITCH),
    "bio": ("바이오·의료", _WAYS_OUT), "tech": ("기술", _WAYS_OUT), "industry": ("산업재·소재", _WAYS_OUT), "consumer": ("소비·금융", _WAYS_OUT),
    "years": ("리포트 유효 기간", {"1": "1년", "2": "2년"}), "stated": ("제시 상승여력", {"0": "제한 없음", "30": "30% 이상"}),
    "market.on": ("투자 시점", {"False": "항상", "index > mean(index, 200)": "지수가 200일선 위일 때"}), "rebalance": ("교체 주기", {"monthly": "매월", "quarterly": "분기"}),
    "portfolio.hold": ("종목 수", {"10": "10종목", "20": "20종목", "30": "30종목", "40": "40종목"}), "portfolio.keep": ("보유 종목 유지", {"1.0": "순위 안일 때만", "2.0": "순위의 2배까지"}),
    "portfolio.parked": ("쉬는 돈", {"cash": "현금", "allweather": "올웨더"}),
}
# The same as a tag on the family tree; what is missing here is named by its value alone.
SIGNAL_TAGS: dict[str, dict[str, str]] = {
    "rs": {"0": "RS 제외", "1": "RS"}, "upside": {"0": "남은 폭 제외", "1": "목표가까지 남은 폭"}, "fresh": {"0": "발표 시기 제외", "1": "최근 발표"}, "count": {"0": "리포트 수 제외", "1": "리포트 수"},
    "high": {"0": "최고가 제외", "1": "52주 최고가"}, "volume": {"0": "거래대금 제외", "1": "거래대금 증가"}, "years": {"1": "리포트 1년", "2": "리포트 2년"},
    "stated": {"0": "상승여력 무관", "30": "상승여력 30% 이상"}, "market.on": {"False": "항상 투자", "index > mean(index, 200)": "상승장만 투자"}, "rebalance": {"monthly": "매월 교체", "quarterly": "분기 교체"},
    "portfolio.keep": {"1.0": "순위 밖이면 교체", "2.0": "느슨한 교체"},
}
GOALS: dict[tuple[str, str], str] = {
    ("gap", "later"): "2024년 이후 지수 대비 연 초과수익", ("gap", "old"): "2008~2019년 지수 대비 연 초과수익", ("mdd", "all"): "2020년 이후 MDD", ("mdd", "old"): "2008~2019년 MDD",
    ("gap", "live"): "확정한 날 이후 지수 대비 초과수익",
}

# Retired strategies that the parameter tests still show, as the evidence for retiring them.
RETIRED: dict[str, str] = {"B_36mo": "36개월 보유 (제외)"}
