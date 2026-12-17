"use client"

import { ChartContainer, ChartTooltip, type ChartConfig } from "@workspace/ui/components/chart"
import { CartesianGrid, Line, LineChart, ReferenceLine, XAxis, YAxis } from "recharts"

import { num, pct } from "@/lib/format"
import type { Lab } from "@/lib/schemas"

const COLORS = ["var(--chart-1)", "var(--chart-2)", "var(--chart-3)"]

/** Average excess return after publication, by the share's RS just before it. */
export function ReportStrength({ reports: r }: { reports: Lab["reports"] }) {
  const config: ChartConfig = Object.fromEntries(r.groups.map((g, i) => [`s${i}`, { label: g.label, color: COLORS[i] }]))
  const data = r.days.map((day, d) => ({ day, ...Object.fromEntries(r.groups.map((g, i) => [`s${i}`, g.mean[d]])) }))
  const last = r.days.length - 1
  const summary = r.groups.map((g) => `${g.label} ${pct(g.mean[last])}p`).join(", ")
  return (
    <figure className="flex min-w-0 flex-col gap-3">
      <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs" aria-label="범례">
        {r.groups.map((g, i) => (
          <li key={g.label} className="flex items-center gap-1.5">
            <svg aria-hidden width="16" height="4"><line x1="0" y1="2" x2="16" y2="2" stroke={COLORS[i]} strokeWidth="2" /></svg>{g.label}
          </li>
        ))}
      </ul>
      <ChartContainer config={config} className="aspect-auto h-72 w-full" role="img" aria-label={`발간 후 ${r.days[last]}거래일의 평균 초과수익: ${summary}`}>
        <LineChart data={data} margin={{ left: 4, right: 12, top: 8, bottom: 0 }}>
          <CartesianGrid vertical={false} />
          <XAxis dataKey="day" type="number" domain={[0, r.days[last] ?? 250]} ticks={[0, 50, 100, 150, 200, 250]} tickLine={false} axisLine={false} tickFormatter={(d: number) => (d === 0 ? "발간" : `${d}일`)} />
          <YAxis tickLine={false} axisLine={false} width={48} tickFormatter={(v: number) => `${v > 0 ? "+" : ""}${v}%`} />
          <ReferenceLine y={0} stroke="var(--muted-foreground)" strokeDasharray="4 3" />
          <ChartTooltip cursor={{ stroke: "var(--border)" }} content={({ active, label }) => {
            const d = r.days.indexOf(Number(label))
            if (!active || d < 0) return null
            return (
              <div className="grid min-w-44 gap-1 rounded-lg border bg-background px-2.5 py-1.5 text-xs shadow-xl">
                <span className="font-medium">발간 후 {r.days[d]}거래일</span>
                {r.groups.map((g) => <span key={g.label} className="flex justify-between gap-4"><span className="text-muted-foreground">{g.label}, {num(g.n[d])}건</span><span className="tabular-nums">{pct(g.mean[d])}p</span></span>)}
              </div>
            )
          }} />
          {r.groups.map((g, i) => <Line key={g.label} dataKey={`s${i}`} type="linear" dot={false} stroke={`var(--color-s${i})`} strokeWidth={2} isAnimationActive={false} />)}
        </LineChart>
      </ChartContainer>
    </figure>
  )
}
