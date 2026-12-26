import type { Ideas, Market } from "@/lib/schemas"

/**
 * The strategies the site follows side by side, in the order of the pages and the messages, told so that they can be
 * followed by hand. Which of them to buy is the reader's choice. The rules themselves are in strategies/*.toml and the names
 * also in verdict/site/catalog.py: tests/test_strategy_words.py compares what is written here with both.
 */
export type StrategyKey = keyof Ideas["strategies"]
export type Rule = readonly [name: string, text: string]
export type Strategy = {
  name: string
  /** Where there is no room. */
  short: string
  /** What it buys, in a sentence or two. */
  what: string
  /** How often it decides, in a few words. */
  rhythm: string
  /** The market whose close decides, and whose next open is the last one to trade at. */
  market: Market
  /** The index it has to beat: its line in nav.json. */
  index: "KOSPI" | "NASDAQ100"
  rules: readonly Rule[]
  /** What to know before following it, besides the figures. */
  cautions: readonly string[]
}

export const STRATEGIES: Record<StrategyKey, Strategy> = {
  top3: {
    name: "미국 상승률 상위 3종목", short: "상위 3종목", market: "US", index: "NASDAQ100", rhythm: "매주 한 번",
    what: "S&P 500과 나스닥 100 종목 중 3·6·9·12개월 수익률의 평균이 가장 높은 3종목을 같은 금액씩 보유합니다. 매주 한 번 순위를 다시 보고, 6위 밖으로 밀린 종목만 바꿉니다.",
    rules: [
      ["리밸런싱일", "매주 마지막 거래일입니다. 그날 미국 종가로 정하고 다음 거래일 시가에 사고팝니다. 보통 한국 시간으로 토요일 새벽의 종가로 정해 월요일 밤 11시 30분(서머타임에는 10시 30분)에 삽니다."],
      ["후보", "그날 S&P 500이나 나스닥 100에 들어 있는 종목입니다."],
      ["순위", "3개월, 6개월, 9개월, 12개월 수익률의 평균이 큰 순서입니다."],
      ["매도", "6위 밖으로 밀린 종목은 리밸런싱일에 팝니다. 4~6위로 내려간 종목은 그대로 둡니다. 그 사이에는 팔지 않고, 손절가도 없습니다."],
      ["매수", "빈자리를 보유하지 않은 종목 중 순위가 높은 것부터 채워 언제나 3종목을 보유합니다."],
      ["비중", "한 종목에 3분의 1씩입니다. 종목이 바뀐 날에만 세 종목의 금액을 다시 같게 맞추고, 바뀌지 않은 주에는 사고팔지 않습니다."],
      ["하락장", "지수가 내려도 현금으로 바꾸지 않습니다. 시장이 크게 떨어지면 함께 크게 떨어집니다."],
    ],
    cautions: [
      "세 종목에 돈이 모두 들어갑니다. 한 회사의 나쁜 소식에 투자금이 하루에 10% 넘게 줄 수 있습니다.",
      "2018~2019년에는 이 규칙으로 해마다 11%쯤 잃었습니다. 같은 때 나스닥 100은 해마다 22%쯤 올랐습니다.",
      "리밸런싱하는 요일만 바꿔도 결과가 크게 달라집니다. 2020년부터의 CAGR은 월요일이면 58%, 수요일이면 79%였습니다.",
      "국내 주식에는 같은 방법이 통하지 않았습니다. 짧은 기간에 크게 오른 종목이 그 뒤에 떨어지는 일이 더 많았습니다.",
      "해외 주식이라 한 해 이익이 250만원을 넘으면 넘는 부분에 양도소득세 22%를 냅니다. 이 사이트의 수익률은 세금을 빼지 않은 값입니다.",
    ],
  },
  dual: {
    name: "듀얼 모멘텀", short: "듀얼 모멘텀", market: "KR", index: "KOSPI", rhythm: "한 달에 네 번",
    what: "한국과 미국의 대표 지수 종목과 학회 리포트 종목 중 최근 3~12개월 수익률이 높은 20종목을 보유합니다. 지수가 100일선보다 낮은 나라의 종목은 사지 않고, 남는 돈은 미국 주식, 채권, 금, 원자재 ETF에 나눠 담습니다(올웨더).",
    rules: [
      ["리밸런싱일", "자금의 4분의 1씩 다른 날에 종목을 다시 고릅니다. 매월 마지막 거래일과 그로부터 5, 10, 15거래일 뒤입니다(국내 거래일 기준). 그날 종가로 정하고 다음 거래일 시가에 사고팝니다."],
      ["후보", "S&P 500, 나스닥 100, 코스피 200, 코스닥 150에 들어 있는 종목과 최근 18개월 안에 대학 투자학회가 매수 리포트를 낸 종목입니다."],
      ["지수", "코스피가 100일선보다 높을 때만 국내 종목을, S&P 500이 100일선보다 높을 때만 미국 종목을 보유합니다."],
      ["조건", "종가가 50일선보다 높고 52주 최고가의 85% 이상인 종목만 남깁니다."],
      ["순위", "3개월 수익률의 40%에 6개월, 9개월, 12개월 수익률의 20%씩을 더한 값이 큰 순서입니다."],
      ["매도", "위의 지수나 조건에 맞지 않거나 30위 밖으로 밀린 종목은 리밸런싱일에 팝니다. 그 사이에는 팔지 않고, 손절가도 없습니다."],
      ["매수", "계속 보유하는 종목은 비중을 5%로 다시 맞추고, 1위부터 5%씩 새로 사서 20종목을 채웁니다. 5%는 그날 리밸런싱하는 자금을 100%로 본 비중입니다."],
      ["남는 돈", "살 종목이 20개보다 적으면 남는 돈은 올웨더에 둡니다. SPYM 30%, TLT 40%, IEF 15%, GLDM 7.5%, DBC 7.5%입니다."],
    ],
    cautions: [
      "지수가 100일선 아래로 내려간 것을 본 뒤에 팝니다. 며칠 사이 급하게 떨어지는 시장은 피하지 못합니다.",
      "지수가 100일선을 오르내리면 싸게 팔고 비싸게 다시 사는 일이 되풀이됩니다.",
      "자금을 네 번에 나눠 리밸런싱하므로 모두 합치면 20종목보다 많이 보유할 때가 있습니다.",
      "미국 종목과 ETF에서 난 이익은 한 해 250만원을 넘는 부분에 양도소득세 22%를 냅니다. 이 사이트의 수익률은 세금을 빼지 않은 값입니다.",
    ],
  },
}
export const KEYS = ["top3", "dual"] as const satisfies StrategyKey[]
export const strategyPath = (key: StrategyKey) => `/strategy/${key}` as const

/** How far down a held share may rank before it is sold. */
export const TOP3 = { stays: 6 } as const
