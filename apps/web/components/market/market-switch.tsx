"use client"

import { SegmentedControl, SegmentedControlItem } from "@workspace/ui/components/segmented-control"

import { Signed } from "@/components/signed"
import { MARKET_NAME, type Rotation } from "@/lib/rotation"
import type { Market } from "@/lib/schemas"

/** The state of each market, which also chooses the one the page is about. */
export function MarketSwitch({ years, market, onMarket }: { years: Record<Market, Rotation>; market: Market; onMarket: (market: Market) => void }) {
  return (
    <SegmentedControl aria-label="시장" value={market} onValueChange={(v) => v && onMarket(v as Market)} className="grid w-full grid-cols-2 rounded-xl p-1">
      {(["KR", "US"] as const).map((key) => {
        const { index, rows, breadth } = years[key], strong = rows.filter((r) => r.rs >= 50).length
        return (
          <SegmentedControlItem key={key} value={key} className="flex h-auto flex-col items-start gap-1 rounded-lg px-3 py-2.5 text-start font-normal whitespace-normal sm:flex-row sm:items-center sm:justify-between sm:gap-4 sm:px-4 data-checked:font-normal">
            <span className="flex items-baseline gap-2">
              <span className="text-sm font-semibold">{MARKET_NAME[key]}</span>
              <span className="text-lg font-semibold sm:text-xl"><Signed value={(index.at(-1)! / index[0]! - 1) * 100} /></span>
              <span className="text-xs text-muted-foreground">1년</span>
            </span>
            <span className="text-xs text-muted-foreground tabular-nums">50일선 위 종목 {breadth}%<span className="mx-1.5 max-sm:hidden">·</span><br className="sm:hidden" />RS 50 이상 업종 {Math.round((strong / rows.length) * 100)}%</span>
          </SegmentedControlItem>
        )
      })}
    </SegmentedControl>
  )
}
