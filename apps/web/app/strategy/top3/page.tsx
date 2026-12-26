import type { Metadata } from "next"

import { StrategyPage } from "@/components/strategy/strategy-page"

export const metadata: Metadata = {
  title: "미국 상승률 상위 3종목",
  description: "S&P 500과 나스닥 100에서 최근 3~12개월 수익률이 가장 높은 세 종목과 지금 순위, 살 수량, 과거 수익률.",
}

export default function Top3Page() {
  return <StrategyPage of="top3" />
}
