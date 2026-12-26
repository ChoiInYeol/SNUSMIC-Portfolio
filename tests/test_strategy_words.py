"""What the site and the bot say about the followed strategies is what their files do."""

import re

from verdict import lake
from verdict.backtest import allweather
from verdict.factory import live
from verdict.factory.followed import DUAL, FOLLOWED, TOP3
from verdict.factory.spec import REWEIGHT
from verdict.prices.indices import INDEX_FUNDS, KOSPI_TR_ETF
from verdict.site.catalog import STRATEGIES
from verdict.telegram import orders

WEB = lake.ROOT / "apps" / "web" / "lib"
TEXT = (WEB / "strategies.ts").read_text(encoding="utf-8")
WORDS = {"top3": TEXT[TEXT.index("  top3: {"):TEXT.index("  dual: {")], "dual": TEXT[TEXT.index("  dual: {"):]}


def test_names_order_market_and_index_are_the_pipelines():
    assert f"KEYS = {[f.key for f in FOLLOWED]}".replace("'", '"') in TEXT
    for f in FOLLOWED:
        assert f'name: "{STRATEGIES[f.key]}"' in WORDS[f.key] and f'market: "{f.markets[0]}"' in WORDS[f.key] and f'index: "{f.against[0]}"' in WORDS[f.key]


def test_the_rule_of_the_three_strongest():
    plan, text = TOP3.plan, WORDS["top3"]
    assert f"TOP3 = {{ stays: {plan.stays} }}" in TEXT and f"{plan.stays}위 밖으로 밀린 종목" in text and f"언제나 {plan.hold}종목을 보유합니다" in text
    assert plan.rebalance == "weekly" and plan.after == (0,) and "매주 마지막 거래일" in text
    assert plan.filters == ("in_index",) and "S&P 500이나 나스닥 100에 들어 있는 종목" in text
    assert plan.score == " + ".join(f"0.25 * change(close, {days})" for days in (63, 126, 189, 252)) and "3개월, 6개월, 9개월, 12개월 수익률의 평균" in text
    assert plan.parked == "cash" and plan.market is None and "지수가 내려도 현금으로 바꾸지 않습니다" in text
    assert plan.reweight == REWEIGHT["changes"] and "종목이 바뀐 날에만 세 종목의 금액을 다시 같게 맞추고" in text


def test_the_rule_of_dual_momentum():
    plan, text = DUAL.plan, WORDS["dual"]
    average, funds = live.average(plan), {allweather.SMALLER.get(ticker, ticker): weight for ticker, weight in allweather.WEIGHTS.items()}
    assert f"코스피가 {average}일선보다 높을 때만 국내 종목을, S&P 500이 {average}일선보다 높을 때만 미국 종목을 보유합니다." in text
    assert f"1위부터 {100 * plan.size:g}%씩 새로 사서 {plan.hold}종목을 채웁니다" in text and f"{plan.stays}위 밖" in text
    assert "5, 10, 15거래일 뒤" in text and plan.after == (0, 5, 10, 15) and plan.rebalance == "monthly" and plan.reweight == REWEIGHT[True]
    assert "in_index | (report_age <= 378)" in plan.filters and "최근 18개월" in text
    assert "close > mean(close, 50)" in plan.filters and "50일선보다 높고" in text and "close >= 0.85 * max(high, 252)" in plan.filters and "52주 최고가의 85% 이상" in text
    assert plan.score.startswith("0.4 * change(close, 63) + 0.2 *") and "3개월 수익률의 40%에 6개월, 9개월, 12개월 수익률의 20%씩" in text
    assert plan.parked == "allweather" and ", ".join(f"{ticker} {100 * weight:g}%" for ticker, weight in funds.items()) in text


def test_the_evening_message_and_the_bot_share_their_sentences():
    said = (WEB / "todo.ts").read_text(encoding="utf-8") + (WEB / "signals.ts").read_text(encoding="utf-8")
    assert all(text in said for text in (orders.TRADED, orders.KEPT, orders.UNRANKED, orders.RETURN, orders.EARLY))


def test_the_index_funds_are_those_the_returns_were_counted_on():
    said = (WEB / "signals.ts").read_text(encoding="utf-8")
    assert {index: name for index, name in re.findall(r'(\w+): "([^"]+)"', said[said.index("ETFS"):].split("}")[0])} == {"KOSPI": "KODEX 코스피TR", "SP500": INDEX_FUNDS["SP500"][0], "NASDAQ100": INDEX_FUNDS["NASDAQ100"][0]}
    assert KOSPI_TR_ETF == "359210.KS" and set(orders.FUND) == set(INDEX_FUNDS)  # KODEX 코스피TR
