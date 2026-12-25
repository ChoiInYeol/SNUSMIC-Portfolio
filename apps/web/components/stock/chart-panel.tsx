"use client"

import { SegmentedControl, SegmentedControlItem } from "@workspace/ui/components/segmented-control"
import { Skeleton } from "@workspace/ui/components/skeleton"
import dynamic from "next/dynamic"

import { useQueryState } from "@/lib/query"

import type { Comparison } from "./compare-chart"
import { CHART_HEIGHT, PriceChart } from "./price-chart"

const CompareChart = dynamic(() => import("./compare-chart").then((m) => m.CompareChart), { ssr: false, loading: () => <Skeleton className={`rounded-lg ${CHART_HEIGHT}`} /> })

/** The two views of the price: its own candles, or its return beside its market's and its industry's. */
export function ChartPanel({ index, sector, ...price }: Comparison & React.ComponentProps<typeof PriceChart>) {
  const [view, setView] = useQueryState("view", "price")
  const compared = view === "index"
  return (
    <div className="flex flex-col gap-3">
      <SegmentedControl value={compared ? "index" : "price"} onValueChange={(value) => setView(value)} aria-label="차트 종류">
        <SegmentedControlItem value="price">주가</SegmentedControlItem>
        <SegmentedControlItem value="index">지수와 비교</SegmentedControlItem>
      </SegmentedControl>
      <noscript><p className="rounded-xl border border-dashed px-4 py-10 text-center text-sm text-muted-foreground">주가와 차트는 자바스크립트를 켜면 보입니다.</p></noscript>
      {compared ? <CompareChart ticker={price.ticker} name={price.name} index={index} sector={sector} /> : <PriceChart {...price} />}
    </div>
  )
}
