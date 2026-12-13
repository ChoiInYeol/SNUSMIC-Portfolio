"use client"

import { ChartContainer, ChartTooltip, type ChartConfig } from "@workspace/ui/components/chart"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@workspace/ui/components/tabs"
import { Bar, BarChart, CartesianGrid, Cell, ReferenceLine, XAxis, YAxis } from "recharts"

import { num, pct } from "@/lib/format"

const config: ChartConfig = { count: { label: "리포트 수" } }

/**
 * One-year excess returns in 20%p bins (histogram pattern): loss bins blue, gain bins red, the last bin
 * open-ended. The mean and median are marked so the gap between them, the skew, is visible at a glance.
 */
export function Histogram({ edges, counts, mean, median, n }: { edges: number[]; counts: number[]; mean: number; median: number; n: number }) {
  const width = (edges[1] ?? 20) - (edges[0] ?? 0)
  const bins = counts.map((count, i) => {
    const lo = edges[i]!
    const open = i === counts.length - 1
    return { x: lo + width / 2, lo, count, label: open ? `${pct(lo, 0)}p 이상` : `${pct(lo, 0)} ~ ${pct(lo + width, 0)}p`, gain: lo >= 0 }
  })
  const top = Math.max(...counts)
  const summary = `1년이 지난 리포트 ${num(n)}건의 시장 대비 초과수익 분포. 가장 많은 구간은 ${bins.find((b) => b.count === top)?.label} (${num(top)}건). `
    + `평균 ${pct(mean)}p, 중앙값 ${pct(median)}p.`

  return (
    <figure className="flex min-w-0 flex-col gap-3">
      <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground" aria-label="범례">
        <li className="flex items-center gap-1.5"><span aria-hidden className="size-2.5 rounded-[2px] bg-down" />시장보다 덜 오름</li>
        <li className="flex items-center gap-1.5"><span aria-hidden className="size-2.5 rounded-[2px] bg-up" />시장보다 더 오름</li>
        <li className="flex items-center gap-1.5">
          <svg aria-hidden width="4" height="12"><line x1="2" y1="0" x2="2" y2="12" stroke="var(--foreground)" strokeWidth="2" /></svg>평균 {pct(mean)}p
        </li>
        <li className="flex items-center gap-1.5">
          <svg aria-hidden width="4" height="12"><line x1="2" y1="0" x2="2" y2="12" stroke="var(--foreground)" strokeWidth="2" strokeDasharray="3 2" /></svg>중앙값 {pct(median)}p
        </li>
      </ul>
      <Tabs defaultValue="chart">
        <TabsList>
          <TabsTrigger value="chart">그래프</TabsTrigger>
          <TabsTrigger value="table">표</TabsTrigger>
        </TabsList>
        <TabsContent value="chart">
          <ChartContainer config={config} className="aspect-auto h-64 w-full" role="img" aria-label={summary}>
            <BarChart data={bins} margin={{ left: 4, right: 12, top: 8, bottom: 0 }} barCategoryGap={2}>
              <CartesianGrid vertical={false} />
              <XAxis dataKey="x" type="number" domain={[edges[0]!, edges.at(-1)! + width]} ticks={[-100, -50, 0, 50, 100, 150, 200]}
                tickLine={false} axisLine={false} tickFormatter={(v: number) => `${v > 0 ? "+" : ""}${v}%`} />
              <YAxis tickLine={false} axisLine={false} width={32} allowDecimals={false} />
              <ChartTooltip
                cursor={{ fill: "var(--muted)", opacity: 0.4 }}
                content={({ active, payload }) => {
                  const b = active ? payload?.[0]?.payload as (typeof bins)[number] | undefined : undefined
                  if (!b) return null
                  return (
                    <div className="rounded-lg border bg-background px-2.5 py-1.5 text-xs shadow-xl">
                      <span className="font-medium">{b.label}</span>
                      <span className="block tabular-nums text-muted-foreground">{num(b.count)}건 ({pct((b.count / n) * 100, 1, false)})</span>
                    </div>
                  )
                }}
              />
              <Bar dataKey="count" radius={[3, 3, 0, 0]} isAnimationActive={false}>
                {bins.map((b) => <Cell key={b.lo} fill={b.gain ? "var(--up)" : "var(--down)"} fillOpacity={0.85} />)}
              </Bar>
              <ReferenceLine x={median} stroke="var(--foreground)" strokeWidth={1.5} strokeDasharray="3 2" />
              <ReferenceLine x={mean} stroke="var(--foreground)" strokeWidth={1.5} />
            </BarChart>
          </ChartContainer>
        </TabsContent>
        <TabsContent value="table">
          <div className="max-h-80 overflow-y-auto rounded-xl border">
            <Table>
              <TableCaption className="sr-only">1년 초과수익 구간별 리포트 수</TableCaption>
              <TableHeader>
                <TableRow>
                  <TableHead scope="col">시장 대비 초과수익</TableHead>
                  <TableHead scope="col" className="text-right">리포트 수</TableHead>
                  <TableHead scope="col" className="text-right">비율</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {bins.map((b) => (
                  <TableRow key={b.lo}>
                    <TableHead scope="row">{b.label}</TableHead>
                    <TableCell className="text-right">{num(b.count)}</TableCell>
                    <TableCell className="text-right">{pct((b.count / n) * 100, 1, false)}</TableCell>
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
