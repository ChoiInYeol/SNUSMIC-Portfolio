"use client"

import { SegmentedControl, SegmentedControlItem } from "@workspace/ui/components/segmented-control"
import { useMemo, useState } from "react"

import { ChartTabs } from "@/components/reports/chart-tabs"
import { Dot, Plot, stepsOf, useReading } from "@/components/reports/plot"
import { num, pct } from "@/lib/format"
import type { Stats } from "@/lib/schemas"

type Study = Stats["event_study"]
type Group = Study["groups"][number]
const THIRDS: Record<Group["key"], string> = { all: "전체", low: "낮은 ⅓", mid: "중간 ⅓", high: "높은 ⅓" }

/** What reports returned against the market in the year after publication: mean with its band, and median. */
export function ExcessPath({ study }: { study: Study }) {
  const [key, setKey] = useState<Group["key"]>("all")
  const group = study.groups.find((g) => g.key === key) ?? study.groups[0]!, { days, horizon } = study, last = days.length - 1

  // One scale for all four, so that choosing another third moves the lines and not the axis.
  const { y, levels } = useMemo(() => {
    const all = study.groups.flatMap((g) => [...g.lo, ...g.hi, ...g.median]), low = Math.min(...all), high = Math.max(...all)
    const y = (value: number) => 97 - ((value - low) / (high - low)) * 94
    return { y, levels: stepsOf(low, high).map((v) => ({ at: y(v), text: v === 0 ? "시장" : pct(v, 0), strong: v === 0 })) }
  }, [study])
  const x = (day: number) => (day / horizon) * 100
  const path = (values: number[]) => values.map((v, i) => `${i ? "L" : "M"}${x(days[i]!).toFixed(2)} ${y(v).toFixed(2)}`).join("")
  const band = `${path(group.hi)}${[...group.lo].map((v, i) => [v, i] as const).reverse().map(([v, i]) => `L${x(days[i]!).toFixed(2)} ${y(v).toFixed(2)}`).join("")}Z`

  const { at: read, live, bind } = useReading({ last, leap: 5, find: (share) => days.reduce((best, d, i) => (Math.abs(d - share * horizon) < Math.abs(days[best]! - share * horizon) ? i : best), 0) })
  const at = read ?? last, range = (i: number) => `${pct(group.lo[i])} ~ ${pct(group.hi[i])}p`

  return (
    <ChartTabs
      title="시장 대비 초과수익" caption={`${group.label}: 발간 후 거래일별 시장 대비 초과수익`} head={["발간 후", "리포트", "평균", "95% 구간", "중앙값"]}
      rows={days.map((d, i) => [`${d}거래일`, num(group.n[i]), `${pct(group.mean[i])}p`, range(i), `${pct(group.median[i])}p`])}
    >
      <figure className="flex flex-col gap-3">
        <figcaption className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 text-xs text-muted-foreground tabular-nums">
          <span aria-live={live} className="flex flex-wrap gap-x-3 gap-y-0.5">
            <span className="min-w-22">발간 후 {days[at]}일</span>
            <span className="flex items-center gap-1.5"><span aria-hidden className="h-0.5 w-3.5 rounded-full bg-chart-1" />평균 <b className="font-semibold text-foreground">{pct(group.mean[at])}p</b><span className="hidden sm:inline">({range(at)})</span></span>
            <span className="flex items-center gap-1.5"><span aria-hidden className="w-3.5 border-t-2 border-dashed border-foreground/60" />중앙값 <b className="font-semibold text-foreground">{pct(group.median[at])}p</b></span>
          </span>
        </figcaption>
        <Plot
          label={`${group.label}: 발간 후 ${horizon}거래일이 지난 리포트 ${num(group.n[last])}건의 평균 초과수익 ${pct(group.mean[last])}p, 95% 구간 ${range(last)}, 중앙값 ${pct(group.median[last])}p. 화살표 키로 날짜를 옮깁니다.`}
          levels={levels} bind={bind} className="h-56 sm:h-64"
          stops={[{ text: "발간", at: 0, align: "start" }, { text: "3개월", at: x(62) }, { text: "6개월", at: x(125) }, { text: "9개월", at: x(187) }, { text: "1년", at: 100, align: "end" }]}
          over={<><Dot x={x(days[at]!)} y={y(group.mean[at]!)} className="bg-chart-1 ring-background" /><Dot x={x(days[at]!)} y={y(group.median[at]!)} className="bg-foreground/60 ring-background" /></>}
        >
          <path d={band} fill="var(--chart-1)" fillOpacity="0.16" />
          {read != null && <line x1={x(days[read]!)} x2={x(days[read]!)} y1="0" y2="100" stroke="var(--foreground)" strokeOpacity="0.3" vectorEffect="non-scaling-stroke" />}
          <path d={path(group.median)} fill="none" stroke="var(--foreground)" strokeOpacity="0.6" strokeWidth="1.75" strokeDasharray="5 4" vectorEffect="non-scaling-stroke" />
          <path d={path(group.mean)} fill="none" stroke="var(--chart-1)" strokeWidth="2" strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
        </Plot>
        <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
          <span id="excess-group">목표 상승여력</span>
          <SegmentedControl aria-labelledby="excess-group" value={key} onValueChange={(v) => v && setKey(v as Group["key"])}>
            {study.groups.map((g) => <SegmentedControlItem key={g.key} value={g.key}>{THIRDS[g.key]}</SegmentedControlItem>)}
          </SegmentedControl>
          {group.range && <span className="tabular-nums">{pct(group.range[0], 0, false)} ~ {pct(group.range[1], 0, false)}</span>}
        </div>
      </figure>
    </ChartTabs>
  )
}
