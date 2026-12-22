"use client"

import { ChartContainer, ChartTooltip, type ChartConfig } from "@workspace/ui/components/chart"
import { useId } from "react"
import { Area, AreaChart, ReferenceLine, XAxis, YAxis } from "recharts"

import { date, pct } from "@/lib/format"

const config: ChartConfig = { gap: { label: "200일선 대비", color: "var(--foreground)" } }

/** How far the index stands from its 200-day average: red above the line, blue below. */
export function GapChart({ name, dates, gap }: { name: string; dates: string[]; gap: number[] }) {
  const id = useId()
  const data = dates.map((day, i) => ({ day, gap: gap[i]! }))
  const top = Math.max(...gap, 0), bottom = Math.min(...gap, 0)
  const zero = top === bottom ? 0 : top / (top - bottom) // where the line crosses, as a share of the filled height
  return (
    <ChartContainer config={config} className="aspect-auto h-36 w-full" role="img"
      aria-label={`${name}의 200일선 대비 차이. ${date(dates[0])} ${pct(gap[0])}, ${date(dates.at(-1))} ${pct(gap.at(-1))}. 최고 ${pct(top)}, 최저 ${pct(bottom)}.`}>
      <AreaChart data={data} margin={{ left: 0, right: 0, top: 6, bottom: 0 }}>
        <defs>
          <linearGradient id={id} x1="0" y1="0" x2="0" y2="1">
            <stop offset={zero} stopColor="var(--up)" />
            <stop offset={zero} stopColor="var(--down)" />
          </linearGradient>
        </defs>
        <XAxis dataKey="day" tickLine={false} axisLine={false} minTickGap={56} tickFormatter={(d: string) => d.slice(0, 7).replace("-", ".")} />
        <YAxis hide domain={[bottom, top]} />
        <ReferenceLine y={0} stroke="var(--muted-foreground)" strokeDasharray="3 3" />
        <ChartTooltip
          cursor={{ stroke: "var(--border)" }}
          content={({ active, payload }) => {
            const p = active ? payload?.[0]?.payload as (typeof data)[number] | undefined : undefined
            return p ? (
              <div className="rounded-lg border bg-background px-2.5 py-1.5 text-xs shadow-xl">
                <span className="text-muted-foreground">{date(p.day)}</span> <span className="ms-2 font-semibold tabular-nums">{pct(p.gap)}</span>
              </div>
            ) : null
          }}
        />
        <Area dataKey="gap" type="linear" baseValue={0} stroke={`url(#${id})`} strokeWidth={1.75} fill={`url(#${id})`} fillOpacity={0.16} isAnimationActive={false} />
      </AreaChart>
    </ChartContainer>
  )
}
