import type { Metadata } from "next"

import { StrategyPage } from "@/components/strategy/strategy-page"

export const metadata: Metadata = {
  title: "듀얼 모멘텀",
  description: "지수가 오를 때만 강한 종목을 보유하는 듀얼 모멘텀 전략의 보유 종목과 수량, 매수 대기 종목, 과거 수익률.",
}

export default function DualPage() {
  return <StrategyPage of="dual" />
}
