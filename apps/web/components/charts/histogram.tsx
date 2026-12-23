"use client"

import { cn } from "@workspace/ui/lib/utils"

import { ChartTabs } from "@/components/reports/chart-tabs"
import { Plot, stepsOf, useReading } from "@/components/reports/plot"
import { num, pct } from "@/lib/format"

/** How one-year excess returns are spread. Mean and median are marked: the gap between them is the few big winners. */
export function Histogram({ edges, counts, mean, median, n }: { edges: number[]; counts: number[]; mean: number; median: number; n: number }) {
  const width = edges[1]! - edges[0]!, first = edges[0]!, bins = counts.length, top = Math.max(...counts) * 1.12 // room for the two names
  const label = (i: number) => (i === bins - 1 ? `${pct(edges[i], 0)}p 이상` : `${pct(edges[i], 0)} ~ ${pct(edges[i]! + width, 0)}p`)
  const share = (i: number) => pct((counts[i]! / n) * 100, 1, false)
  const x = (value: number) => ((value - first) / (width * bins)) * 100, y = (count: number) => 100 - (count / top) * 100
  const { at, live, bind } = useReading({ last: bins - 1, leap: 4, find: (s) => Math.floor(s * bins) })
  const lost = counts.reduce((sum, count, i) => (edges[i]! < 0 ? sum + count : sum), 0)

  return (
    <ChartTabs title="1년 초과수익 분포" caption="1년 초과수익 구간별 리포트 수" head={["시장 대비", "리포트", "비율"]} rows={counts.map((count, i) => [label(i), num(count), share(i)])}>
      <figure className="flex flex-col gap-3">
        <figcaption aria-live={live} className="flex min-h-4 flex-wrap items-center gap-x-3 text-xs text-muted-foreground tabular-nums">
          {at == null ? (
            <>
              <span className="flex items-center gap-1.5"><span aria-hidden className="size-2.5 rounded-[2px] bg-down/80" />시장 하회 <b className="font-semibold text-foreground">{num(lost)}건</b></span>
              <span className="flex items-center gap-1.5"><span aria-hidden className="size-2.5 rounded-[2px] bg-up/80" />시장 상회 <b className="font-semibold text-foreground">{num(n - lost)}건</b></span>
            </>
          ) : <span>{label(at)} <b className="font-semibold text-foreground">{num(counts[at])}건</b> ({share(at)})</span>}
        </figcaption>
        <Plot
          label={`1년이 지난 리포트 ${num(n)}건의 시장 대비 초과수익 분포. ${num(lost)}건이 시장을 밑돌았습니다. 평균 ${pct(mean)}p, 중앙값 ${pct(median)}p. 화살표 키로 구간을 옮깁니다.`}
          levels={stepsOf(0, top, 3).map((v) => ({ at: y(v), text: v ? num(v) : "0건", strong: v === 0 }))} bind={bind} className="h-56 sm:h-64"
          stops={[{ text: pct(first, 0), at: 0, align: "start" }, { text: "시장", at: x(0) }, { text: "+100%", at: x(100) }, { text: "+200% 이상", at: 100, align: "end" }]}
          over={
            <>
              <span aria-hidden className="absolute inset-0 flex items-end gap-px">
                {counts.map((count, i) => <span key={edges[i]} className={cn("flex-1 rounded-t-[2px] transition-opacity", edges[i]! < 0 ? "bg-down" : "bg-up", at == null || at === i ? "opacity-80" : "opacity-35")} style={{ height: `${100 - y(count)}%` }} />)}
              </span>
              <Mark at={x(median)} side="left" dashed>중앙값 {pct(median)}p</Mark>
              <Mark at={x(mean)} side="right">평균 {pct(mean)}p</Mark>
            </>
          }
        >{null}</Plot>
      </figure>
    </ChartTabs>
  )
}

function Mark({ at, side, dashed, children }: { at: number; side: "left" | "right"; dashed?: boolean; children: React.ReactNode }) {
  return (
    <span aria-hidden className={cn("pointer-events-none absolute inset-y-0 border-s-[1.5px] border-foreground", dashed && "border-dashed")} style={{ left: `${at}%` }}>
      <span className={cn("absolute top-0 px-1.5 text-[0.6875rem] font-medium whitespace-nowrap text-foreground", side === "left" ? "right-0" : "left-0")}>{children}</span>
    </span>
  )
}
