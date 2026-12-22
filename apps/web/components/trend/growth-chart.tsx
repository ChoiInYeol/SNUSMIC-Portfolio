"use client"

import { ChartContainer, ChartTooltip, type ChartConfig } from "@workspace/ui/components/chart"
import { CartesianGrid, Line, LineChart, ReferenceArea, XAxis, YAxis } from "recharts"

import type { TrendIndex } from "@/lib/schemas"

const SERIES = [
  { key: "rule", label: "전략", color: "var(--chart-1)", width: 2.25, dash: undefined },
  { key: "index", label: "지수", color: "var(--chart-2)", width: 1.5, dash: undefined },
  { key: "parked", label: "올웨더", color: "var(--muted-foreground)", width: 1.5, dash: "5 4" },
] as const
const config: ChartConfig = Object.fromEntries(SERIES.map((s) => [s.key, { label: s.label, color: s.color }]))
const times = (v: number) => `${v >= 10 ? v.toFixed(0) : v.toFixed(1)}배`

/** Stretches of months the rule held shares, as first and last date. */
function stretches(dates: string[], on: number[]): [string, string][] {
  const out: [string, string][] = []
  on.forEach((held, i) => {
    if (!held) return
    const last = out.at(-1)
    if (i > 0 && on[i - 1] && last) last[1] = dates[i]!
    else out.push([dates[Math.max(i - 1, 0)]!, dates[i]!])
  })
  return out
}

/** What 1 grew into, on a log scale: equal heights are equal ratios. Months in shares are shaded. */
export function GrowthChart({ name, dates, on, curves }: { name: string; dates: string[]; on: number[]; curves: TrendIndex["test"]["curves"] }) {
  const data = dates.map((day, i) => ({ day, on: on[i]!, rule: curves.rule[i]!, index: curves.index[i]!, parked: curves.parked[i]! }))
  const all = SERIES.flatMap((s) => curves[s.key]), low = Math.min(...all), high = Math.max(...all)
  const ticks = [0.25, 0.5, 1, 2, 4, 8, 16, 32].filter((t) => t >= low * 0.8 && t <= high * 1.2)
  const years = dates.filter((d, i) => i > 0 && d.slice(0, 4) !== dates[i - 1]!.slice(0, 4)) // the first month of each year
  return (
    <figure className="flex min-w-0 flex-col gap-3">
      <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs" aria-label="범례">
        {SERIES.map((s) => (
          <li key={s.key} className="flex items-center gap-1.5">
            <svg aria-hidden width="16" height="4" className="shrink-0"><line x1="0" y1="2" x2="16" y2="2" stroke={s.color} strokeWidth="2" strokeDasharray={s.dash} /></svg>
            <span className={s.key === "rule" ? "font-semibold" : "text-muted-foreground"}>{s.label}</span>
            <span className="tabular-nums">{times(curves[s.key].at(-1)!)}</span>
          </li>
        ))}
        <li className="flex items-center gap-1.5 text-muted-foreground"><span aria-hidden className="h-3 w-4 rounded-[2px] bg-up/15" />주식 보유 기간</li>
      </ul>
      <ChartContainer config={config} className="aspect-auto h-72 w-full sm:h-80" role="img"
        aria-label={`${name}: 1을 투자했을 때의 가치, 로그 눈금. ${SERIES.map((s) => `${s.label} ${times(curves[s.key].at(-1)!)}`).join(", ")}`}>
        <LineChart data={data} margin={{ left: 4, right: 12, top: 8, bottom: 0 }}>
          {stretches(dates, on).map(([from, to]) => <ReferenceArea key={from} x1={from} x2={to} fill="var(--up)" fillOpacity={0.08} strokeOpacity={0} />)}
          <CartesianGrid vertical={false} />
          <XAxis dataKey="day" ticks={years} tickLine={false} axisLine={false} minTickGap={24} tickFormatter={(d: string) => d.slice(0, 4)} />
          <YAxis scale="log" domain={[low * 0.9, high * 1.1]} ticks={ticks} allowDataOverflow tickLine={false} axisLine={false} width={44} tickFormatter={times} />
          <ChartTooltip
            cursor={{ stroke: "var(--border)" }}
            content={({ active, payload }) => {
              const p = active ? payload?.[0]?.payload as (typeof data)[number] | undefined : undefined
              return p ? (
                <div className="grid min-w-36 gap-1 rounded-lg border bg-background px-2.5 py-1.5 text-xs shadow-xl">
                  <span className="font-medium">{p.day.slice(0, 7).replace("-", ".")}, {p.on ? "주식" : "올웨더"} 보유</span>
                  {SERIES.map((s) => <span key={s.key} className="flex justify-between gap-4"><span className="text-muted-foreground">{s.label}</span><span className="tabular-nums">{p[s.key].toFixed(2)}배</span></span>)}
                </div>
              ) : null
            }}
          />
          {SERIES.map((s) => <Line key={s.key} dataKey={s.key} type="linear" dot={false} isAnimationActive={false} stroke={s.color} strokeWidth={s.width} strokeDasharray={s.dash} />)}
        </LineChart>
      </ChartContainer>
    </figure>
  )
}
