"use client"

import { KpiList } from "@/components/kpi"
import { Tick, useFreshQuotes } from "@/components/live/live"
import { Signed } from "@/components/signed"
import { bookNow } from "@/lib/book"
import { krw } from "@/lib/format"
import type { HeldShare } from "@/lib/holdings"

/** The model book at the latest prices beside its published value. */
export function BookSummary({ held, nav, initial, today, asOf, since, mix, usdkrw }: {
  held: HeldShare[]; nav: number; initial: number
  /** The change of the published day, shown until there are prices. */
  today: number | null
  asOf: string; since: string; mix: string; usdkrw: number
}) {
  const now = bookNow(held, nav, useFreshQuotes([...held.map((h) => h.ticker), "USDKRW"]), usdkrw)
  const value = now?.value ?? nav, change = now?.today ?? today, total = (value / initial - 1) * 100
  return (
    <KpiList items={[
      { label: "하루 변동, 원화 기준", value: <Tick value={change}><Signed value={change} digits={2} /></Tick>, detail: now ? `오른 종목 ${now.up}, 내린 종목 ${now.down}` : `${asOf} 종가` },
      { label: "평가액", value: <Tick value={value}>{krw(value)}</Tick>, detail: now ? `${asOf} 종가 ${krw(nav)}` : `${asOf} 종가` },
      { label: "누적 수익률", value: <Tick value={total}><Signed value={total} /></Tick>, detail: `${since}년부터, 백테스트` },
      { label: "보유", value: `${held.length}종목`, detail: mix },
    ]} />
  )
}
