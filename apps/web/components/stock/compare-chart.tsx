"use client"

import { IconRefresh } from "@tabler/icons-react"
import { Button } from "@workspace/ui/components/button"
import { Empty, EmptyContent, EmptyHeader, EmptyTitle } from "@workspace/ui/components/empty"
import { Skeleton } from "@workspace/ui/components/skeleton"
import { useMemo } from "react"

import { TimeChart, type TimeSeries } from "@/components/charts/time-chart"
import { epochDay, isoOf } from "@/lib/bars"
import { onDays, weeklyOnDays } from "@/lib/compare"
import { retryPastPrices, usePastPrices } from "@/lib/prices/use-history"
import { useQueryState } from "@/lib/query"
import type { RangeKey } from "@/lib/ranges"

import { CHART_HEIGHT } from "./price-chart"

export type Comparison = {
  index: { key: string; label: string }
  /** The industry's equal-weight index, once a week. */
  sector: { label: string; weeks: string[]; values: (number | null)[] } | undefined
}

/** The share, its market and its industry from 0% on the first day in view. */
export function CompareChart({ ticker, name, index, sector }: Comparison & { ticker: string; name: string }) {
  const share = usePastPrices(ticker), market = usePastPrices(index.key)
  const [range] = useQueryState("range", "1Y")
  const drawn = useMemo(() => {
    if (!share.history || !market.history) return null
    const { day, close } = share.history
    const other = onDays(market.history.day, market.history.close, day)
    const industry = sector && weeklyOnDays(sector.weeks.map(epochDay), sector.values, day)
    // Every line has to have a value on the first day, or it would start its 0% later than the others.
    const from = day.findIndex((_, i) => other[i] != null && (!industry || industry[i] != null))
    if (from < 0) return null
    const series: TimeSeries[] = [
      { key: "share", label: name, color: "--chart-1", values: close.slice(from), width: 3 },
      { key: "index", label: index.label, color: "--chart-2", values: other.slice(from) },
    ]
    if (industry) series.push({ key: "sector", label: sector.label, color: "--chart-3", values: industry.slice(from) })
    return { dates: day.slice(from).map(isoOf), series }
  }, [share.history, market.history, sector, name, index.label])

  const failed = [[ticker, share], [index.key, market]] as const
  if (failed.some(([, past]) => past.state === "failed" || past.state === "none")) {
    return (
      <Empty className={`flex-none border ${CHART_HEIGHT}`}>
        <EmptyHeader><EmptyTitle>시세를 불러오지 못했습니다</EmptyTitle></EmptyHeader>
        <EmptyContent><Button variant="outline" onClick={() => { for (const [key, past] of failed) if (past.state !== "ready") retryPastPrices(key) }}><IconRefresh data-icon="inline-start" />다시 시도</Button></EmptyContent>
      </Empty>
    )
  }
  if (!drawn) return <Skeleton className={`rounded-lg ${CHART_HEIGHT}`} />
  return (
    <div className="flex flex-col gap-2">
      <TimeChart label={`${name}, ${index.label}${sector ? `, ${sector.label}` : ""} 수익률 비교`} {...drawn} format="pct" scale="percent" initial={range as RangeKey} className={CHART_HEIGHT} />
      {sector && <p className="text-xs text-muted-foreground">업종은 지금 그 업종에 있는 종목을 같은 비중으로 담았을 때의 수익률입니다.</p>}
    </div>
  )
}
