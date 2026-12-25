"use client"

import { SegmentedControl, SegmentedControlItem } from "@workspace/ui/components/segmented-control"
import { Skeleton } from "@workspace/ui/components/skeleton"
import { cn } from "@workspace/ui/lib/utils"
import dynamic from "next/dynamic"
import { useMemo, useRef, useState } from "react"

import { Signed } from "@/components/signed"
import { date, pct } from "@/lib/format"
import { useNear } from "@/lib/near"
import { fallsFrom, measure, RANGES, type RangeKey } from "@/lib/ranges"

import { ChartTable, ChartTools, PLOT_HEIGHT } from "./chart-tools"
import type { Mark } from "./marks"
import { DASHES, isChange, textOf, valueOn, type Scale, type TimeFormat, type TimeSeries } from "./series"
import { useTimeline, type Timeline } from "./use-timeline"

export { formatOf, type TimeFormat, type TimeSeries } from "./series"

type Drawing = {
  /** What the chart shows; its name for screen readers and on a picture of it. */
  label: string
  series: TimeSeries[]
  format: TimeFormat
  /** `percent` restarts every line at 0% on the first day in view, to compare from any day. */
  scale?: Scale
  /** A pane below with how far each line stands under its highest value since the first day in view. */
  falls?: boolean
  /** A line where something began, with a word. */
  mark?: Mark
  className?: string
}
export type PlotProps = Drawing & { timeline: Timeline; /** 1 on the days to shade, 0 on the others, in the colour of this token. */ shade?: number[]; tint?: string }

export type TimeChartProps = Drawing & {
  dates: string[]
  /** Yearly growth and deepest fall of each line over the days in view. Not for money that is paid in along the way. */
  stats?: boolean
  initial?: RangeKey
  /** 1 on the dates to shade, 0 on the others, and what the shade means. Red unless it has a token of its own. */
  shade?: { on: number[]; label: string; color?: string }
  /** The buttons for a table and a picture of the chart. Off for a small chart beside its own numbers. */
  tools?: boolean
}

/**
 * Lines over time, drawn by TradingView Lightweight Charts. The legend is the readout: it shows the last day, or the day
 * under the pointer or the arrow keys, so a finger never covers a tooltip. A page with its own readout or controls takes
 * the parts (`useTimeline`, `Plot`, `RangePicker`, `ChartTools`) instead.
 */
export function TimeChart({ label, dates, series, format, scale = "linear", stats = false, falls, mark, initial, shade, tools = true, className }: TimeChartProps) {
  const timeline = useTimeline(dates, initial)
  const { view, at, point } = timeline
  const [asTable, setAsTable] = useState(false)
  const measured = useMemo(() => (stats ? series.map((s) => (s.pane ? null : measure(dates, s.values, view.from, view.to))) : null), [stats, dates, series, view])
  const fallen = useMemo(() => (falls ? series.map((s) => (s.pane ? null : fallsFrom(s.values, view.from))) : null), [falls, series, view.from])
  const drawing = { label, series, format, scale, falls, timeline }
  const said = (s: TimeSeries) => { const value = valueOn(s, at, view.from, scale); return value == null ? "–" : isChange(s, scale) ? <Signed value={value} /> : textOf(s, value, format) }
  const list = (of: TimeSeries[]) => (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs" aria-label="범례">
      {of.map((s) => <li key={s.key} className="flex items-center gap-1.5"><Name of={s} /><span className="font-medium tabular-nums">{said(s)}</span></li>)}
    </ul>
  )

  return (
    <figure className="flex min-w-0 flex-col gap-3">
      <figcaption className="flex flex-wrap items-start justify-between gap-x-6 gap-y-2">
        <div className="flex min-w-0 flex-col gap-1.5">
          <span className="text-xs text-muted-foreground tabular-nums">
            {point == null && scale === "percent" ? `${date(dates[view.from])}부터 ${date(dates[at])}까지` : date(dates[at])}
          </span>
          {stats || falls ? <>
            <table className="w-fit text-xs [&_td]:ps-3 [&_td]:text-right [&_th]:ps-3 [&_th]:text-right [&_th]:font-normal [&_thead]:text-muted-foreground">
              <caption className="sr-only">{label}, {date(dates[view.from])}부터 {date(dates[view.to])}까지</caption>
              <thead>
                <tr className="align-bottom [&>th]:whitespace-nowrap"><td /><th scope="col">{scale === "percent" ? "수익률" : "값"}</th>{falls && <th scope="col">고점 대비</th>}{stats && <><th scope="col">연평균<br />(CAGR)</th><th scope="col">최대 낙폭<br />(MDD)</th></>}</tr>
              </thead>
              <tbody>
                {series.map((s, i) => !s.pane && (
                  <tr key={s.key}>
                    <th scope="row" className="ps-0! text-left!"><Name of={s} /></th>
                    <td className="font-medium">{said(s)}</td>
                    {falls && <td>{pct(fallen![i]![at])}</td>}
                    {stats && <><td><Signed value={measured![i]?.cagr} /></td><td>{pct(measured![i]?.mdd)}</td></>}
                  </tr>
                ))}
              </tbody>
            </table>
            {series.some((s) => s.pane) && list(series.filter((s) => s.pane))}
          </> : list(series)}
          {shade && <p className="flex items-center gap-1.5 text-xs text-muted-foreground"><span aria-hidden className="h-3 w-4 rounded-[2px] opacity-15" style={{ background: `var(${shade.color ?? "--up"})` }} />{shade.label}</p>}
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <RangePicker timeline={timeline} />
          {tools && <ChartTools {...drawing} asTable={asTable} onTable={setAsTable} />}
        </div>
      </figcaption>
      {asTable ? <ChartTable {...drawing} className={className} /> : <Plot {...drawing} mark={mark} shade={shade?.on} tint={shade?.color} className={className} />}
    </figure>
  )
}

const Name = ({ of: s }: { of: TimeSeries }) => (
  <span className="inline-flex items-center gap-1.5"><Swatch color={s.color} dash={s.dash} /><span className={s.width === 3 ? "font-semibold" : "text-muted-foreground"}>{s.label}</span></span>
)

export function RangePicker({ timeline: { offered, starts, range, show } }: { timeline: Timeline }) {
  if (offered.length < 2) return null
  return (
    <SegmentedControl value={range ?? ""} onValueChange={(key) => show(starts.get(key as RangeKey)!)} aria-label="기간">
      {RANGES.filter((r) => offered.includes(r.key)).map((r) => <SegmentedControlItem key={r.key} value={r.key} className="max-[22rem]:px-1.5">{r.label}</SegmentedControlItem>)}
    </SegmentedControl>
  )
}

const Waiting = () => <Skeleton className="size-full rounded-lg" />
const Canvas = dynamic(() => import("./time-chart-canvas"), { ssr: false, loading: Waiting })

/** The drawing alone. It is a slider over days: the arrow keys move the day whose values a readout shows. */
export function Plot({ label, className, ...drawing }: PlotProps) {
  const { series, format, scale, timeline: { dates, view, at, setPoint, chart } } = drawing
  const box = useRef<HTMLDivElement>(null), near = useNear(box) // the drawing library is loaded for readers who get to a chart
  const move = (day: number | null) => { setPoint(day); chart.current?.point(day) }

  function onKey(event: React.KeyboardEvent) {
    const page = Math.max(1, Math.round((view.to - view.from) / 10))
    const step = { ArrowLeft: -1, ArrowRight: 1, ArrowDown: -1, ArrowUp: 1, PageDown: -page, PageUp: page }[event.key]
    const next = event.key === "Home" ? view.from : event.key === "End" ? view.to : event.key === "Escape" ? null : step ? Math.min(Math.max(at + step, view.from), view.to) : undefined
    if (next === undefined) return
    event.preventDefault()
    move(next)
  }

  const said = series.map((s) => { const value = valueOn(s, at, view.from, scale); return `${s.label} ${value == null ? "없음" : textOf(s, value, format, scale)}` })
  return (
    <div
      ref={box} role="slider" tabIndex={0} onKeyDown={onKey} onBlur={() => move(null)}
      aria-label={`${label}, 날짜`} aria-valuemin={view.from} aria-valuemax={view.to} aria-valuenow={at} aria-valuetext={`${date(dates[at])} ${said.join(", ")}`}
      className={cn("w-full rounded-lg outline-none focus-visible:ring-2 focus-visible:ring-ring", PLOT_HEIGHT, className)}
    >
      {near ? <Canvas {...drawing} /> : <Waiting />}
    </div>
  )
}

export function Swatch({ color, dash }: { color: string; dash?: TimeSeries["dash"] }) {
  return (
    <svg aria-hidden width="16" height="4" className="shrink-0">
      <line x1="0" y1="2" x2="16" y2="2" stroke={`var(${color})`} strokeWidth="2" strokeDasharray={dash && DASHES[dash].join(" ")} />
    </svg>
  )
}
