"use client"

import { ChartContainer, ChartTooltip, ChartTooltipContent, type ChartConfig } from "@workspace/ui/components/chart"
import { krw } from "@/lib/format"
import { CartesianGrid, Line, LineChart as RechartsLineChart, XAxis, YAxis } from "recharts"

export type LineSeries = { key: string; label: string; color: string; values: number[]; dashed?: boolean; emphasis?: boolean }

// Formatters live here because a server page cannot pass functions to a client component.
const FORMATS = {
  krw: { value: krw, axis: (v: number) => `${(v / 1e8).toFixed(v >= 1e9 ? 0 : 1)}억` },
  growth: { value: (v: number) => `${v.toFixed(2)}배`, axis: (v: number) => `${v.toFixed(1)}배` },
}

export function LineChart({ dates, series, unit, label }: {
  dates: string[]
  series: LineSeries[]
  unit: keyof typeof FORMATS
  label: string
}) {
  const { value: format, axis: axisFormat } = FORMATS[unit]
  // Strategy keys like "D+_chandelier" are not valid CSS custom property names, so series get positional ids.
  const config: ChartConfig = Object.fromEntries(series.map((s, i) => [`s${i}`, { label: s.label, color: s.color }]))
  const data = dates.map((date, d) => ({ date, ...Object.fromEntries(series.map((s, i) => [`s${i}`, s.values[d]])) }))
  const first = data[0], last = data.at(-1)
  return (
    <figure className="flex flex-col gap-3">
      <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs" aria-label="범례">
        {series.map((s) => (
          <li key={s.key} className="flex items-center gap-1.5">
            <svg aria-hidden width="16" height="4" className="shrink-0">
              <line x1="0" y1="2" x2="16" y2="2" stroke={s.color} strokeWidth="2" strokeDasharray={s.dashed ? "4 3" : undefined} />
            </svg>
            <span className={s.emphasis ? "font-semibold" : "text-muted-foreground"}>{s.label}</span>
            <span className="tabular-nums">{format(s.values.at(-1) ?? 0)}</span>
          </li>
        ))}
      </ul>
      <ChartContainer config={config} className="aspect-auto h-72 w-full sm:h-80" role="img" aria-label={`${label}. ${first?.date}부터 ${last?.date}까지. ${series.map((s) => `${s.label} ${format(s.values.at(-1) ?? 0)}`).join(", ")}`}>
        <RechartsLineChart data={data} margin={{ left: 4, right: 12, top: 8, bottom: 0 }}>
          <CartesianGrid vertical={false} />
          <XAxis dataKey="date" tickLine={false} axisLine={false} minTickGap={48} tickFormatter={(d: string) => d.slice(0, 7).replace("-", ".")} />
          <YAxis tickLine={false} axisLine={false} width={56} tickFormatter={axisFormat} />
          <ChartTooltip
            content={<ChartTooltipContent indicator="line" labelFormatter={(d) => String(d).replaceAll("-", ".")} formatter={(value, name) => (
              <div className="flex w-full items-center justify-between gap-4">
                <span className="text-muted-foreground">{config[String(name)]?.label}</span>
                <span className="font-semibold tabular-nums">{format(Number(value))}</span>
              </div>
            )} />}
          />
          {series.map((s, i) => (
            <Line key={s.key} dataKey={`s${i}`} type="linear" dot={false} isAnimationActive={false}
              stroke={`var(--color-s${i})`} strokeWidth={s.emphasis ? 2.5 : 1.5} strokeDasharray={s.dashed ? "4 3" : undefined} />
          ))}
        </RechartsLineChart>
      </ChartContainer>
    </figure>
  )
}
