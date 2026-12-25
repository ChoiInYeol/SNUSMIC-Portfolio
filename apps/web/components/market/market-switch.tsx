"use client"

import { SegmentedControl, SegmentedControlItem } from "@workspace/ui/components/segmented-control"

import { Signed } from "@/components/signed"
import { MARKET_NAME, type Rotation } from "@/lib/rotation"
import type { Market } from "@/lib/schemas"

/** How each market's shares did, equally weighted, which also chooses the one the page is about. */
export function MarketSwitch({ years, market, onMarket }: { years: Record<Market, Rotation>; market: Market; onMarket: (market: Market) => void }) {
  return (
    <SegmentedControl aria-label="시장" value={market} onValueChange={(v) => v && onMarket(v as Market)} className="grid w-full grid-cols-2 rounded-xl p-1">
      {(["KR", "US"] as const).map((key) => {
        const { index, breadth } = years[key]
        return (
          <SegmentedControlItem key={key} value={key} className="flex h-auto flex-col items-start gap-1 rounded-lg px-3 py-2.5 text-start font-normal whitespace-normal sm:flex-row sm:items-center sm:justify-between sm:gap-4 sm:px-4 data-checked:font-normal">
            <span className="flex flex-wrap items-baseline gap-x-2">
              <span className="text-sm font-semibold">{MARKET_NAME[key]}</span>
              <span className="text-lg font-semibold sm:text-xl"><Signed value={(index.at(-1)! / index[0]! - 1) * 100} /></span>
              <span className="text-xs text-muted-foreground max-sm:w-full">종목 평균 1년 수익률</span>
            </span>
            <span className="text-xs text-muted-foreground tabular-nums">50일선 위 종목 {breadth}%</span>
          </SegmentedControlItem>
        )
      })}
    </SegmentedControl>
  )
}
