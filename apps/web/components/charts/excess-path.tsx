"use client"

import { ChartContainer, ChartTooltip, type ChartConfig } from "@workspace/ui/components/chart"
import { SegmentedControl, SegmentedControlItem } from "@workspace/ui/components/segmented-control"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@workspace/ui/components/tabs"
import { useState } from "react"
import { Area, CartesianGrid, ComposedChart, Line, ReferenceLine, XAxis, YAxis } from "recharts"

import { num, pct } from "@/lib/format"
import type { Stats } from "@/lib/schemas"

type Study = Stats["event_study"]
type Group = Study["groups"][number]

const config: ChartConfig = {
  mean: { label: "평균", color: "var(--chart-1)" },
  band: { label: "평균의 95% 구간", color: "var(--chart-1)" },
  median: { label: "중앙값", color: "var(--muted-foreground)" },
}

function Legend() {
  return (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground" aria-label="범례">
      <li className="flex items-center gap-1.5">
        <svg aria-hidden width="16" height="4"><line x1="0" y1="2" x2="16" y2="2" stroke="var(--chart-1)" strokeWidth="2" /></svg>평균
      </li>
      <li className="flex items-center gap-1.5">
        <span aria-hidden className="h-2.5 w-4 rounded-[2px] bg-chart-1/20" />평균의 95% 구간 (종목 단위 부트스트랩)
      </li>
      <li className="flex items-center gap-1.5">
        <svg aria-hidden width="16" height="4"><line x1="0" y1="2" x2="16" y2="2" stroke="var(--muted-foreground)" strokeWidth="2" strokeDasharray="4 3" /></svg>중앙값
      </li>
    </ul>
  )
}

/** Mean excess return after publication with its band and the median, by stated-upside third (line-chart pattern). */
export function ExcessPath({ study }: { study: Study }) {
  const [key, setKey] = useState<Group["key"]>("all")
  const group = study.groups.find((g) => g.key === key) ?? study.groups[0]!
  const data = study.days.map((day, i) => ({
    day, mean: group.mean[i], median: group.median[i], band: [group.lo[i], group.hi[i]] as [number, number], n: group.n[i],
  }))
  const last = data.at(-1)!
  const summary = `${group.label}: 발간 후 ${study.horizon}거래일이 지난 리포트 ${num(last.n)}건의 평균 초과수익 ${pct(last.mean)}p, `
    + `95% 구간 ${pct(last.band[0])}p에서 ${pct(last.band[1])}p, 중앙값 ${pct(last.median)}p.`

  return (
    <figure className="flex min-w-0 flex-col gap-3">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="flex flex-col gap-1.5">
          <span id="excess-group" className="text-xs text-muted-foreground">리포트가 제시한 상승여력</span>
          <SegmentedControl aria-labelledby="excess-group" value={key} onValueChange={(v) => v && setKey(v as Group["key"])} className="max-w-full overflow-x-auto">
            {study.groups.map((g) => (
              <SegmentedControlItem key={g.key} value={g.key} title={g.range ? `${pct(g.range[0], 0, false)} ~ ${pct(g.range[1], 0, false)}` : undefined}>
                {g.key === "all" ? "전체" : g.key === "low" ? "하위 ⅓" : g.key === "mid" ? "중위 ⅓" : "상위 ⅓"}
              </SegmentedControlItem>
            ))}
          </SegmentedControl>
        </div>
        <Legend />
      </div>

      <Tabs defaultValue="chart">
        <TabsList>
          <TabsTrigger value="chart">그래프</TabsTrigger>
          <TabsTrigger value="table">표</TabsTrigger>
        </TabsList>
        <TabsContent value="chart">
          <ChartContainer config={config} className="aspect-auto h-72 w-full sm:h-80" role="img" aria-label={summary}>
            <ComposedChart data={data} margin={{ left: 4, right: 12, top: 8, bottom: 0 }}>
              <CartesianGrid vertical={false} />
              <XAxis dataKey="day" type="number" domain={[0, study.horizon]} ticks={[0, 50, 100, 150, 200, 250]} tickLine={false} axisLine={false}
                tickFormatter={(d: number) => (d === 0 ? "발간" : `${d}일`)} />
              <YAxis tickLine={false} axisLine={false} width={48} tickFormatter={(v: number) => `${v > 0 ? "+" : ""}${v}%`} />
              <ReferenceLine y={0} stroke="var(--border)" strokeWidth={1.5} />
              <ChartTooltip
                cursor={{ stroke: "var(--border)" }}
                content={({ active, payload }) => {
                  const p = active ? payload?.[0]?.payload as (typeof data)[number] | undefined : undefined
                  if (!p) return null
                  return (
                    <div className="grid min-w-44 gap-1 rounded-lg border bg-background px-2.5 py-1.5 text-xs shadow-xl">
                      <span className="font-medium">발간 후 {p.day}거래일, {num(p.n)}건</span>
                      <span className="flex justify-between gap-4"><span className="text-muted-foreground">평균</span><span className="tabular-nums">{pct(p.mean)}p</span></span>
                      <span className="flex justify-between gap-4"><span className="text-muted-foreground">95% 구간</span><span className="tabular-nums">{pct(p.band[0])} ~ {pct(p.band[1])}</span></span>
                      <span className="flex justify-between gap-4"><span className="text-muted-foreground">중앙값</span><span className="tabular-nums">{pct(p.median)}p</span></span>
                    </div>
                  )
                }}
              />
              <Area dataKey="band" type="linear" stroke="none" fill="var(--color-band)" fillOpacity={0.18} isAnimationActive={false} activeDot={false} />
              <Line dataKey="median" type="linear" dot={false} stroke="var(--color-median)" strokeWidth={1.5} strokeDasharray="4 3" isAnimationActive={false} />
              <Line dataKey="mean" type="linear" dot={false} stroke="var(--color-mean)" strokeWidth={2} isAnimationActive={false} />
            </ComposedChart>
          </ChartContainer>
        </TabsContent>
        <TabsContent value="table">
          <div className="max-h-80 overflow-y-auto rounded-xl border">
            <Table>
              <TableCaption className="sr-only">{group.label}: 발간 후 거래일별 시장 대비 초과수익</TableCaption>
              <TableHeader>
                <TableRow>
                  <TableHead scope="col">발간 후</TableHead>
                  <TableHead scope="col" className="text-right">건수</TableHead>
                  <TableHead scope="col" className="text-right">평균</TableHead>
                  <TableHead scope="col" className="text-right">95% 구간</TableHead>
                  <TableHead scope="col" className="text-right">중앙값</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {data.map((p) => (
                  <TableRow key={p.day}>
                    <TableHead scope="row">{p.day}거래일</TableHead>
                    <TableCell className="text-right">{num(p.n)}</TableCell>
                    <TableCell className="text-right">{pct(p.mean)}p</TableCell>
                    <TableCell className="text-right">{pct(p.band[0])} ~ {pct(p.band[1])}</TableCell>
                    <TableCell className="text-right">{pct(p.median)}p</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        </TabsContent>
      </Tabs>
      <figcaption className="text-xs/relaxed text-muted-foreground">{summary}</figcaption>
    </figure>
  )
}
