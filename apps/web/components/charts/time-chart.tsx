"use client"

import { SegmentedControl, SegmentedControlItem } from "@workspace/ui/components/segmented-control"
import { Skeleton } from "@workspace/ui/components/skeleton"
import { cn } from "@workspace/ui/lib/utils"
import dynamic from "next/dynamic"
import { useRef, useState } from "react"

import { Signed } from "@/components/signed"
import { date, krw, num, pct } from "@/lib/format"
import { measure, RANGES, rangesFor, startOf, type RangeKey } from "@/lib/ranges"

export type TimeSeries = {
  key: string
  label: string
  /** A theme token such as "--chart-1". */
  color: string
  values: (number | null)[]
  width?: 1 | 2 | 3
  dash?: "dashed" | "dotted"
  /** Filled down to the axis. */
  area?: boolean
  /** Red above this value and blue below it, both filled. */
  base?: number
}

const FORMATS = {
  pct: (v: number) => pct(v),
  share: (v: number) => pct(v, 0, false),
  krw: (v: number) => krw(v),
  times: (v: number) => `${v.toFixed(v >= 10 ? 1 : 2)}배`,
  points: (v: number) => num(v, v >= 1000 ? 0 : 1),
  rank: (v: number) => num(v),
} as const
export type TimeFormat = keyof typeof FORMATS
export const formatOf = (format: TimeFormat) => FORMATS[format]

export type TimeChartProps = {
  /** What the chart shows; its name for screen readers. */
  label: string
  dates: string[]
  series: TimeSeries[]
  format: TimeFormat
  /** `percent` restarts every line at 0% on the first day in view, to compare from any day. */
  scale?: "linear" | "log" | "percent"
  /** Yearly growth and deepest fall of each line over the days in view. Not for money that is paid in along the way. */
  stats?: boolean
  initial?: RangeKey
  /** 1 on the dates to shade, 0 on the others, and what the shade means. */
  shade?: { on: number[]; label: string }
  className?: string
}

export type Handle = { show: (from: number, to: number) => void; point: (index: number | null) => void }

const Canvas = dynamic(() => import("./time-chart-canvas"), { ssr: false, loading: () => <Skeleton className="size-full rounded-lg" /> })

/**
 * Lines over time, drawn by TradingView Lightweight Charts. The legend is the readout: it shows the last day, or the day
 * under the pointer or the arrow keys, so a finger never covers a tooltip.
 */
export function TimeChart(props: TimeChartProps) {
  const { label, dates, series, format, scale = "linear", stats = false, shade, className } = props
  const offered = rangesFor(dates)
  const start = props.initial && offered.includes(props.initial) ? props.initial : "ALL"
  const [range, setRange] = useState<RangeKey | null>(start)
  const [view, setView] = useState(() => ({ from: startOf(dates, start), to: dates.length - 1 }))
  const [point, setPoint] = useState<number | null>(null)
  const [spoken, setSpoken] = useState(false) // read values aloud only when the arrow keys move the pointer
  const handle = useRef<Handle | null>(null)

  const at = point ?? view.to
  const write = FORMATS[format]
  const firstOf = (values: (number | null)[]) => values.slice(view.from, view.to + 1).find((v) => v != null)
  const read = (s: TimeSeries) => {
    const value = s.values[at]
    if (value == null) return "–"
    if (scale !== "percent") return write(value)
    const first = firstOf(s.values)
    return first ? <Signed value={(value / first - 1) * 100} /> : "–"
  }

  function choose(key: RangeKey) {
    setRange(key)
    handle.current?.show(startOf(dates, key), dates.length - 1)
  }

  function onKey(event: React.KeyboardEvent) {
    const step = { ArrowLeft: -1, ArrowRight: 1, PageUp: -12, PageDown: 12 }[event.key]
    const next = event.key === "Home" ? view.from : event.key === "End" ? view.to : event.key === "Escape" ? null : step ? Math.min(Math.max(at + step, view.from), view.to) : undefined
    if (next === undefined) return
    event.preventDefault()
    setSpoken(true)
    setPoint(next)
    handle.current?.point(next)
  }

  return (
    <figure className="flex min-w-0 flex-col gap-3">
      <figcaption className="flex flex-wrap items-start justify-between gap-x-6 gap-y-2">
        <div className="flex min-w-0 flex-col gap-1.5">
          <span className="text-xs text-muted-foreground tabular-nums">
            {date(dates[at])}{point == null && scale === "percent" && <> ({date(dates[view.from])}부터)</>}
          </span>
          <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs" aria-label="범례" aria-live={spoken ? "polite" : "off"}>
            {series.map((s) => {
              const m = stats ? measure(dates, s.values, view.from, view.to) : null
              return (
                <li key={s.key} className="flex items-center gap-1.5">
                  <Swatch color={s.color} dash={s.dash} />
                  <span className={s.width === 3 ? "font-semibold" : "text-muted-foreground"}>{s.label}</span>
                  <span className="font-medium tabular-nums">{read(s)}</span>
                  {m && <span className="text-muted-foreground tabular-nums">{m.cagr == null ? `수익률 ${pct(m.change)}` : `CAGR ${pct(m.cagr)}`}, MDD {pct(m.mdd)}</span>}
                </li>
              )
            })}
            {shade && <li className="flex items-center gap-1.5 text-muted-foreground"><span aria-hidden className="h-3 w-4 rounded-[2px] bg-up/15" />{shade.label}</li>}
          </ul>
        </div>
        {offered.length > 1 && (
          <SegmentedControl value={range ?? ""} onValueChange={(value) => choose(value as RangeKey)} aria-label="기간">
            {RANGES.filter((r) => offered.includes(r.key)).map((r) => <SegmentedControlItem key={r.key} value={r.key}>{r.label}</SegmentedControlItem>)}
          </SegmentedControl>
        )}
      </figcaption>
      <div
        role="img" tabIndex={0} onKeyDown={onKey} onBlur={() => { setSpoken(false); setPoint(null); handle.current?.point(null) }}
        aria-label={`${label}. ${date(dates[view.from])}부터 ${date(dates[view.to])}까지. 화살표 키로 날짜를 옮깁니다.`}
        className={cn("h-72 w-full rounded-lg outline-none focus-visible:ring-2 focus-visible:ring-ring sm:h-80", className)}
      >
        <Canvas
          dates={dates} series={series} format={format} scale={scale} shade={shade?.on} view={view} handle={handle}
          onPoint={setPoint} onView={(from, to, dragged) => { setView((v) => (v.from === from && v.to === to ? v : { from, to })); if (dragged) setRange(null) }}
        />
      </div>
    </figure>
  )
}

const DASH = { dashed: "5 3", dotted: "1.5 2.5" } as const

export function Swatch({ color, dash }: { color: string; dash?: TimeSeries["dash"] }) {
  return (
    <svg aria-hidden width="16" height="4" className="shrink-0">
      <line x1="0" y1="2" x2="16" y2="2" stroke={`var(${color})`} strokeWidth="2" strokeDasharray={dash && DASH[dash]} />
    </svg>
  )
}
