"""What people call every club, strategy, index and setting. The pipeline writes keys and numbers; this module is the one
place that says what a key means, and site/export.py fails on a key that is missing here."""
from __future__ import annotations

# The funds held while an index does not trend up (backtest/allweather.py), as a reader knows them.
PARKED: dict[str, str] = {"SPY": "미국 주식", "TLT": "미국 장기채", "IEF": "미국 중기채", "GLD": "금", "DBC": "원자재"}

# One fund for each sector, by its code: the sector, and what the fund is called. Each was the largest, on 2026-12-25, of the
# funds that hold that sector alone, without leverage, options or debt, and were a year old. verdict/market/sector_funds.py ranks them.
SECTOR_FUNDS: dict[str, dict[str, tuple[str, str]]] = {
    "KR": {
        "396500": ("반도체", "TIGER 반도체TOP10"), "455850": ("반도체 소재·장비", "SOL AI반도체소부장"), "139260": ("IT·전자", "TIGER 200 IT"),
        "157490": ("인터넷·소프트웨어", "TIGER 소프트웨어"), "487240": ("전력기기", "KODEX AI전력핵심설비"), "0091P0": ("원자력", "TIGER 코리아원자력"),
        "385510": ("신재생에너지", "KODEX 신재생에너지액티브"), "305720": ("2차전지", "KODEX 2차전지산업"), "091180": ("자동차", "KODEX 자동차"),
        "466920": ("조선", "SOL 조선TOP3플러스"), "139230": ("중공업", "TIGER 200 중공업"), "449450": ("방산", "PLUS K방산"),
        "421320": ("우주항공", "PLUS 우주항공"), "445290": ("로봇", "KODEX 로봇액티브"), "117700": ("건설", "KODEX 건설"),
        "117680": ("철강", "KODEX 철강"), "117460": ("에너지·화학", "KODEX 에너지화학"), "140710": ("해운·항공", "KODEX 운송"),
        "462900": ("바이오·헬스케어", "KoAct 바이오헬스케어액티브"), "466940": ("은행", "TIGER 은행고배당플러스TOP10"), "102970": ("증권", "KODEX 증권"),
        "140700": ("보험", "KODEX 보험"), "329200": ("리츠·인프라", "TIGER 리츠부동산인프라"), "228790": ("화장품", "TIGER 화장품"),
        "438900": ("음식료", "HANARO Fn K-푸드"), "228800": ("여행·레저", "TIGER 여행레저"), "300950": ("게임", "KODEX 게임산업"),
        "475050": ("엔터테인먼트", "ACE KPOP포커스"),
    },
    "US": {ticker: (sector, ticker) for ticker, sector in {
        "VGT": "기술", "SMH": "반도체", "IGV": "소프트웨어", "CIBR": "사이버보안", "FDN": "인터넷", "BOTZ": "로봇", "XLC": "미디어·통신", "XLF": "금융", "KRE": "지역은행",
        "XLV": "헬스케어", "IBB": "바이오", "IHI": "의료기기", "XLE": "에너지", "URA": "우라늄·원자력", "XLU": "유틸리티", "GRID": "전력망", "XLI": "산업재", "ITA": "항공·방산",
        "IYT": "운송", "PAVE": "인프라 건설", "ITB": "주택 건설", "VNQ": "부동산", "XLB": "소재", "GDX": "금광", "COPX": "구리", "XLY": "경기소비재", "XLP": "필수소비재",
    }.items()},
}

CLUBS: dict[str, str] = {
    "smic": "서울대 SMIC",
    "yig": "연세대 YIG",
    "star": "성균관대 STAR",
    "kuvic": "고려대 KUVIC",
    "ewha": "이화여대 EIA",
    "voera": "홍익대 Voera",
}

INDEXES: dict[str, str] = {"KOSPI200": "코스피 200", "KOSDAQ150": "코스닥 150"}

BENCHMARKS: dict[str, str] = {"KOSPI": "코스피", "KOSPI200": "코스피 200", "NASDAQ100": "나스닥 100", "SP500": "S&P 500",
                              "US_TOP10": "미국 시총 상위 10", "KR_TOP10": "한국 시총 상위 10"}

STRATEGIES: dict[str, str] = {"top3": "미국 상승률 상위 3종목", "dual": "듀얼 모멘텀"}

# Monthly relative-strength portfolios (verdict/market/backtest.py RULES): name, what it holds
RS_RULES: dict[str, tuple[str, str]] = {
    "rs": ("RS 상위 20종목", "최근 1년 동안 가장 많이 오른 20종목을 보유합니다."),
    "trend": ("상승장에만 RS 상위 20종목", "지수가 200일선보다 높을 때만, RS가 80 이상이고 50일선과 200일선보다 높은 종목을 보유합니다. 지수가 200일선보다 낮으면 현금으로 둡니다."),
    "industry": ("강한 업종의 강한 종목", "RS가 가장 높은 업종 4개에서 RS가 높은 종목을 5개씩 보유합니다."),
    "high": ("52주 신고가에 가까운 종목", "52주 최고가에서 5% 안쪽인 종목 중 RS가 높은 20종목을 보유합니다."),
    "pullback": ("눌림목 매수", "RS가 80 이상이면서 최근 한 달 수익률이 가장 낮은 20종목을 보유합니다."),
    "improving": ("RS가 빠르게 오른 종목", "RS가 50 이상이면서 최근 한 달 동안 RS가 가장 많이 오른 20종목을 보유합니다."),
    "weak": ("RS가 가장 낮은 종목", "RS가 가장 낮은 20종목을 보유합니다."),
    "equal": ("고르지 않고 전부 보유", "비교용입니다. 거래대금이 큰 순서로 300종목까지 같은 금액씩 보유합니다."),
}

# The conditions of strategies/pool-signals.toml: name, what each value is called, and what it does.
_USE = {"0": "사용 안 함", "1": "사용", "False": "사용 안 함", "True": "사용"}
CONDITIONS: dict[str, tuple[str, dict[str, str], str]] = {
    "strength": ("RS", _USE, "상대강도입니다. 최근 3~12개월 동안 많이 오른 종목부터 삽니다."),
    "high": ("52주 고점", _USE, "주가가 52주 최고가에 가까운 종목부터 삽니다."),
    "volume": ("거래대금 증가", _USE, "최근 한 달 거래대금이 1년 평균보다 많이 늘어난 종목부터 삽니다."),
    "calm": ("낮은 변동성", _USE, "최근 3개월 동안 주가가 덜 출렁인 종목부터 삽니다."),
    "dip": ("최근 한 달 하락", _USE, "최근 한 달 동안 많이 내린 종목부터 삽니다."),
    "report": ("최근 리포트", _USE, "학회 리포트가 나온 지 얼마 안 된 종목부터 삽니다. 리포트가 없는 종목도 있어서 다른 신호와 함께만 씁니다."),
    "filters.pool": ("매수 후보", {"in_index | (report_age <= 378)": "지수 종목과 리포트 종목", "in_index": "지수 종목만", "report_age <= 378": "리포트 종목만"},
                     "지수 종목은 S&P 500, 나스닥 100, 코스피 200, 코스닥 150의 구성 종목이고, 리포트 종목은 최근 18개월 안에 학회가 매수 리포트를 낸 종목입니다. 코스닥 150 종목은 2015년 10월부터, 미국 종목은 2017년부터 들어 있습니다."),
    "filters.home_up": ("주식을 보유하는 때", {"False": "항상", "home > mean(home, 100)": "지수가 100일선 위일 때만", "home > mean(home, 200)": "지수가 200일선 위일 때만"},
                        "국내 종목은 코스피, 미국 종목은 S&P 500을 봅니다. 교체일에 지수가 그 선보다 낮으면 그 나라 주식을 모두 팔고 다음 교체일까지 사지 않습니다."),
    "filters.above_50": ("50일선 위 종목만 매수", _USE, "주가가 최근 50일 평균보다 낮은 종목은 사지 않고, 보유하고 있으면 교체일에 팝니다."),
    "filters.near_high": ("많이 내린 종목 제외", _USE, "주가가 52주 최고가보다 15% 넘게 낮은 종목은 사지 않고, 보유하고 있으면 교체일에 팝니다."),
    "portfolio.hold": ("보유 종목 수", {"10": "10종목", "20": "20종목", "30": "30종목", "40": "40종목"}, "같은 금액씩 나눠 삽니다. 조건에 맞는 종목이 모자라면 적게 보유합니다."),
    "rebalance": ("종목 교체 주기", {"monthly": "매월", "quarterly": "3개월마다"}, "이때마다 순위를 다시 매겨 종목을 바꿉니다."),
    "portfolio.keep": ("팔지 않고 두는 순위", {"1.0": "보유 종목 수까지", "1.5": "보유 종목 수의 1.5배까지", "2.0": "보유 종목 수의 2배까지"}, "20종목을 보유할 때 1.5배면, 순위가 30위 안인 종목은 교체일에도 팔지 않습니다."),
    "portfolio.parked": ("주식을 사지 않은 돈", {"cash": "현금", "allweather": "올웨더"}, "올웨더는 미국 주식, 채권, 금, 원자재 ETF에 나눠 담는 방법입니다."),
    "leave": ("교체일 전 매도", {"never": "하지 않음", "trend": "주가가 200일선 아래로 내려가면"}, "교체일을 기다리지 않고 다음 거래일에 팝니다."),
}

# Ways to decide what to hold next year (verdict/factory/windows.py): name, and what it does. Dual momentum stands beside them under its own name.
WAYS: dict[str, tuple[str, str]] = {
    "five": ("최근 5년 성적으로 선택", "해마다 그 전 5년 동안 평균 성적이 가장 좋았던 조건을 골라 1년 동안 씁니다."),
    "three": ("최근 3년 성적으로 선택", "같은 방법으로 그 전 3년만 봅니다."),
    "all": ("2008년부터의 성적으로 선택", "같은 방법으로 2008년부터 그 전 해까지 모두 봅니다."),
    "alike": ("시장 상태가 같았던 달의 성적으로 선택", "매달 새로 고릅니다. 지금과 시장 상태가 같았던 과거의 달만 봅니다. 자주 바꿔서 거래 비용이 더 듭니다."),
    "top": ("최근 5년 1등 조합 사용", "조건을 하나씩 고르지 않고, 그 전 5년 수익률이 가장 높았던 조합 하나를 1년 동안 씁니다."),
    "mix": ("고르지 않고 모든 조합에 투자", "모든 조합에 같은 금액씩 나눠 넣습니다. 이보다 수익률이 높아야 고른 의미가 있습니다."),
    "KOSPI": (BENCHMARKS["KOSPI"], "배당을 포함한 수익률입니다."), "SP500": (BENCHMARKS["SP500"], "배당을 포함해 원화로 계산한 수익률입니다."),
}
FOLLOWED = "이 사이트가 따르는 두 전략 중 하나입니다. 과거 성적을 보고 만든 규칙이라 실제보다 좋게 나왔을 수 있습니다."
# States of the market at the start of a month: name, and how it is told.
MARKET_STATES: dict[str, tuple[str, str]] = {
    "turned_up": ("막 오르기 시작한 시장", "코스피가 200일선 위로 올라온 지 3개월이 안 된 때"), "up": ("오르던 시장", "코스피가 200일선 위에 3개월 넘게 있던 때"),
    "turned_down": ("막 내리기 시작한 시장", "코스피가 200일선 아래로 내려온 지 3개월이 안 된 때"), "down": ("내리던 시장", "코스피가 200일선 아래에 3개월 넘게 있던 때"),
}
POOLS: dict[str, str] = {**INDEXES, "REPORTS": "학회 리포트 종목", "POOL": "한국·미국 대표 지수 종목과 학회 리포트 종목", "US": "S&P 500과 나스닥 100 종목"}

# Retired strategies that the parameter tests still show, as the evidence for retiring them.
RETIRED: dict[str, str] = {"W_allweather_chandelier": "리포트 종목을 사서 고점에서 크게 내리면 매도 (예전 전략)",
                           "S_msharpe": "리포트 종목을 위험 대비 수익이 가장 높은 비중으로 보유 (예전 전략)", "B_36mo": "리포트 종목을 사서 3년 보유 (예전 전략)"}
