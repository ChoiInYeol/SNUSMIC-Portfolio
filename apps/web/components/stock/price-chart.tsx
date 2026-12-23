"use client"

import { IconRefresh } from "@tabler/icons-react"
import { Button } from "@workspace/ui/components/button"
import { Empty, EmptyContent, EmptyDescription, EmptyHeader, EmptyTitle } from "@workspace/ui/components/empty"
import { SegmentedControl, SegmentedControlItem } from "@workspace/ui/components/segmented-control"
import { Skeleton } from "@workspace/ui/components/skeleton"
import { Toggle } from "@workspace/ui/components/toggle"
import { cn } from "@workspace/ui/lib/utils"
import dynamic from "next/dynamic"
import { useEffect, useMemo, useRef, useState } from "react"

import { Signed } from "@/components/signed"
import { atOrBefore, average, barOf, epochDay, isoOf, join, unitFor, volumeText, withQuote, type Bars, type Daily } from "@/lib/bars"
import { dayOf, targetLine } from "@/lib/calls"
import { num, pct } from "@/lib/format"
import { localTime } from "@/lib/prices/session"
import { retryPastPrices, usePastPrices } from "@/lib/prices/use-history"
import { useQuote } from "@/lib/prices/use-quote"
import { useQueryState } from "@/lib/query"
import { RANGES, type RangeKey } from "@/lib/ranges"
import type { Market, Report } from "@/lib/schemas"

import { CallSwatch } from "./call-swatch"
import { EventStrip, type ShareEvent } from "./event-strip"
import type { Marks } from "./marks"
import type { PriceHandle } from "./price-canvas"
import { buyId, sellId, type Trade } from "./trade"

const loadCanvas = () => import("./price-canvas")
const Canvas = dynamic(loadCanvas, { ssr: false, loading: () => <Skeleton className="size-full rounded-lg" /> })

const FIRST: RangeKey = "1Y"
const AXIS = 62 // px the price scale takes from the candles
export const CHART_HEIGHT = "h-[21rem] w-full sm:h-[27rem]"

type Window = { from: number; to: number } // daily indices

/** The ranges worth offering. The history usually starts five years back, not at the listing: then "5년" is the whole of it. */
function rangesOf(day: number[] | undefined, long: boolean): RangeKey[] {
  if (!day) return ["3M", "6M", "1Y", "3Y", "5Y", ...(long ? ["ALL" as const] : [])]
  const span = day.at(-1)! - day[0]!
  return [...RANGES.filter((r) => r.key !== "10Y" && r.days < span * 0.97).map((r) => r.key), Math.abs(span - 1826) < 45 ? "5Y" : "ALL"]
}

function windowOf(day: number[], range: RangeKey, near: ShareEvent | undefined): Window {
  const to = day.length - 1
  if (near) return { from: Math.max(0, near.from - 63), to: Math.min(to, Math.max(near.to, near.from + 126) + 10) }
  const { days } = RANGES.find((r) => r.key === range)!
  return { from: atOrBefore(day, day[to]! - days) + 1, to }
}

type Props = {
  ticker: string
  name: string
  market: Market
  reports: (Report & { club_label: string })[]
  trades: Trade[]
  stop: number | null
  /** Whether a club wrote about the share so long ago that its history reaches further back than five years. */
  long: boolean
}

/** Candles with what the clubs and the model book did, drawn by TradingView Lightweight Charts from prices the browser asks for. */
export function PriceChart({ ticker, name, market, reports, trades, stop, long }: Props) {
  const past = usePastPrices(ticker), quote = useQuote(ticker)
  const daily = useMemo(
    () => past.history && withQuote(past.history, quote, quote ? epochDay(localTime(market, new Date(quote.at * 1000)).day) : 0),
    [past.history, quote, market])
  const day = daily?.day

  const [shown, setShown] = useState({ reports: true, trades: true })
  const events = useMemo(() => (daily ? eventsOf(daily, market, reports, trades) : []), [daily, market, reports, trades])
  const visible = useMemo(() => events.filter((e) => (e.kind === "report" ? shown.reports : shown.trades)), [events, shown])
  const counts = { reports: events.filter((e) => e.kind === "report").length, trades: events.length - events.filter((e) => e.kind === "report").length }

  const [address, setRange] = useQueryState("range", FIRST)
  const [mark, setMark] = useQueryState("mark", "")
  const offered = rangesOf(day, long)
  const range = offered.find((key) => key === address) ?? (offered.includes(FIRST) ? FIRST : offered.at(-1)!)

  const [near, setNear] = useState("") // an event outside the range that was asked for, which the window opens around
  const [asked, setAsked] = useState(0)
  const [moved, setMoved] = useState(false)
  const [seen, setSeen] = useState<Window | null>(null)
  // `asked` counts the presses on a range: the same one twice brings the window back after the reader moved it.
  const goal = useMemo(() => (day ? { asked, ...windowOf(day, range, events.find((e) => e.id === near)) } : null), [day, range, near, events, asked])
  const view = seen ?? goal

  const [followed, setFollowed] = useState("")
  if (view && mark !== followed) {
    setFollowed(mark)
    const event = events.find((e) => e.id === mark)
    if (event && (event.from < view.from || event.from > view.to)) { setNear(mark); setMoved(true) }
  }

  const frame = useRef<HTMLDivElement>(null)
  const [width, setWidth] = useState(0)
  useEffect(() => {
    void loadCanvas() // beside the prices, not after them
    const watch = new ResizeObserver(([entry]) => setWidth(entry!.contentRect.width))
    watch.observe(frame.current!)
    return () => watch.disconnect()
  }, [])

  const unit = goal && width ? unitFor(goal.to - goal.from + 1, width - AXIS) : null
  const drawn = useMemo(() => {
    if (!daily || !unit) return null
    const bars = join(daily, unit)
    return { bars, dates: bars.end.map((i) => isoOf(daily.day[i]!)), averages: [50, 200].map((n) => { const all = average(daily.close, n); return bars.end.map((i) => all[i]!) }) }
  }, [daily, unit])
  const marks = useMemo(() => drawn && marksOf(drawn.bars, visible, shown.trades ? stop : null, mark, market), [drawn, visible, shown.trades, stop, mark, market])

  const handle = useRef<PriceHandle | null>(null)
  const latest = useRef(drawn)
  useEffect(() => { latest.current = drawn })
  const [from, to] = [goal?.from, goal?.to]
  useEffect(() => {
    const bars = latest.current?.bars
    if (bars && from != null && to != null) handle.current?.show(barOf(bars, from), barOf(bars, to))
  }, [from, to, asked, unit])

  const [pointed, setPointed] = useState<{ bar: number; over: string[] } | null>(null)
  const [spoken, setSpoken] = useState(false) // read values aloud only when the arrow keys move the pointer
  const bars = drawn?.bars
  const last = bars && view ? barOf(bars, view.to) : 0
  const chosen = events.find((e) => e.id === mark)
  const rest = bars && view && chosen && chosen.from >= view.from && chosen.from <= view.to ? barOf(bars, chosen.from) : last
  const at = pointed && bars && pointed.bar < bars.end.length ? pointed.bar : rest
  const here = pointed && bars ? visible.filter((e) => (pointed.over.length ? pointed.over.includes(e.id) : barOf(bars, e.from) === at)) : []

  function choose(key: RangeKey) {
    setRange(key)
    setNear("")
    setMoved(false)
    setPointed(null)
    setAsked((n) => n + 1)
  }

  function pick(ids: string[]) {
    // A second press on a group goes on to its next report.
    setMark(ids.length ? ids[(ids.indexOf(mark) + 1) % ids.length]! : null)
  }

  function onKey(event: React.KeyboardEvent) {
    if (!bars || !view) return
    const step = { ArrowLeft: -1, ArrowRight: 1, PageUp: -12, PageDown: 12 }[event.key]
    const first = barOf(bars, view.from)
    if (event.key === "Enter" && here.length) return pick(here.map((e) => e.id))
    if (event.key === "Escape") { setPointed(null); setMark(null); handle.current?.point(null); return }
    const next = event.key === "Home" ? first : event.key === "End" ? last : step ? Math.min(Math.max(at + step, first), last) : null
    if (next == null) return
    event.preventDefault()
    setSpoken(true)
    setPointed({ bar: next, over: [] })
    handle.current?.point(next)
  }

  if (past.state === "failed" || past.state === "none") {
    return (
      <Empty className={cn("flex-none border", CHART_HEIGHT)}>
        <EmptyHeader>
          <EmptyTitle>{past.state === "none" ? "시세가 없는 종목입니다" : "시세를 불러오지 못했습니다"}</EmptyTitle>
          <EmptyDescription>{past.state === "none" ? "상장폐지되었거나 시세가 제공되지 않습니다." : "나머지 정보는 아래에서 그대로 볼 수 있습니다."}</EmptyDescription>
        </EmptyHeader>
        {past.state === "failed" && <EmptyContent><Button variant="outline" onClick={() => retryPastPrices(ticker)}><IconRefresh data-icon="inline-start" />다시 시도</Button></EmptyContent>}
      </Empty>
    )
  }

  return (
    <figure className="flex min-w-0 flex-col gap-2">
      <figcaption className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2">
        <Readout daily={daily} bars={bars} at={at} market={market} live={spoken} />
        <SegmentedControl value={moved ? "" : range} onValueChange={(value) => choose(value as RangeKey)} aria-label="기간">
          {offered.map((key) => <SegmentedControlItem key={key} value={key}>{RANGES.find((r) => r.key === key)!.label}</SegmentedControlItem>)}
        </SegmentedControl>
      </figcaption>
      <div
        ref={frame} id="price-chart" role="group" aria-roledescription="차트" tabIndex={0} onKeyDown={onKey}
        onBlur={() => { setSpoken(false); setPointed(null); handle.current?.point(null) }}
        aria-label={`${name} 주가 차트. ${daily && view ? `${inWords(daily, view, market)}. ` : ""}화살표 키로 날짜를 옮깁니다.`}
        className={cn("scroll-mt-32 rounded-lg outline-none focus-visible:ring-2 focus-visible:ring-ring", CHART_HEIGHT)}
      >
        {drawn && marks && view ? (
          <Canvas
            {...drawn} market={market} marks={marks} handle={handle}
            view={{ from: barOf(drawn.bars, view.from), to: barOf(drawn.bars, view.to) }}
            onPoint={(bar, over) => setPointed(bar == null ? null : { bar, over })} onPick={pick}
            onView={(first, end, dragged) => {
              const now = latest.current?.bars
              if (!now) return
              setSeen({ from: now.start[first]!, to: now.end[end]! })
              if (dragged) setMoved(true)
            }}
          />
        ) : <Skeleton className="size-full rounded-lg" />}
      </div>
      <ul className="flex min-h-7 flex-wrap items-center gap-x-4 gap-y-1 text-xs" aria-label="범례">
        {[50, 200].map((n, k) => (
          <li key={n} className="flex items-center gap-1.5 text-muted-foreground">
            <span aria-hidden className={cn("w-4", k ? "h-0.5 bg-muted-foreground/55" : "h-px bg-foreground/75")} />
            {n}일선 <span className="tabular-nums text-foreground">{priceText(drawn?.averages[k]?.[at], market)}</span>
          </li>
        ))}
        {reports.length > 0 && (
          <li>
            <Toggle size="sm" pressed={shown.reports} onPressedChange={(on) => setShown((s) => ({ ...s, reports: on }))} variant="outline" className={TOGGLE}>
              <CallSwatch />리포트 {counts.reports || reports.length}건
            </Toggle>
          </li>
        )}
        {trades.length > 0 && (
          <li>
            <Toggle size="sm" pressed={shown.trades} onPressedChange={(on) => setShown((s) => ({ ...s, trades: on }))} variant="outline" className={TOGGLE}>
              <svg aria-hidden viewBox="0 0 16 8" className="h-2 w-4! fill-primary"><path d="M3.5 0 7 7H0zM12.5 8 9 1h7z" /></svg>모델 매매 {trades.length}회
            </Toggle>
          </li>
        )}
      </ul>
      {visible.length > 0 ? <EventStrip events={visible} here={here} mark={mark} onMark={setMark} market={market} />
        : !daily && reports.length + trades.length > 0 && <Skeleton className="h-18 rounded-lg sm:h-10" />}
    </figure>
  )
}

const TOGGLE = "text-xs aria-pressed:bg-transparent not-aria-pressed:text-muted-foreground not-aria-pressed:line-through"
const dotted = (day: number) => isoOf(day).replaceAll("-", ".")
const priceText = (value: number | null | undefined, market: Market) => num(value, market === "US" ? 2 : 0)

/** What the picture shows at a glance, for who cannot see it. */
function inWords({ day, close, high, low }: Daily, { from, to }: Window, market: Market): string {
  const [top, bottom] = [Math.max(...high.slice(from, to + 1)), Math.min(...low.slice(from, to + 1))]
  return `${dotted(day[from]!)}부터 ${dotted(day[to]!)}까지 ${pct((close[to]! / close[from]! - 1) * 100)}, 최고 ${priceText(top, market)}, 최저 ${priceText(bottom, market)}`
}

/** Reports and trades on the days the chart holds, in time order. */
function eventsOf(daily: Daily, market: Market, reports: Props["reports"], trades: Trade[]): ShareEvent[] {
  const held = (index: number, price: number) => Math.min(Math.max(price, daily.low[index]!), daily.high[index]!) // on its candle, whatever each side adjusts for
  const last = daily.day.length - 1
  return [
    ...reports.flatMap((report): ShareEvent[] => {
      const from = dayOf(daily, report.date), target = targetLine(report, daily, market)
      return from < 0 ? [] : [{ kind: "report", id: report.id, from, to: target?.to ?? from, report, target }]
    }),
    ...trades.flatMap((trade): ShareEvent[] => {
      const from = dayOf(daily, trade.entry_date), end = trade.exit_date ? dayOf(daily, trade.exit_date) : last
      if (from < 0) return []
      const line = { from, entry: held(from, trade.entry_price), to: end, exit: trade.exit_price == null ? daily.close[last]! : held(end, trade.exit_price) }
      const buy: ShareEvent = { kind: "buy", id: buyId(trade), from, to: end, trade, line }
      return trade.exit_date ? [buy, { kind: "sell", id: sellId(trade), from: end, to: end, trade, line }] : [buy]
    }),
  ].sort((a, b) => a.from - b.from)
}

function marksOf(bars: Bars, events: ShareEvent[], stop: number | null, selected: string, market: Market): Marks {
  const at = (index: number) => barOf(bars, index)
  const reports = events.flatMap((e) => (e.kind === "report" ? [e] : []))
  return {
    selected, stop,
    reports: reports.map((e) => ({ id: e.id, at: at(e.from), below: e.report.stance !== "sell", label: e.report.club_label })),
    targets: reports.flatMap((e) => (e.target ? [{ ...e.target, id: e.id, from: at(e.target.from), to: at(e.target.to), label: `목표 ${priceText(e.target.price, market)}` }] : [])),
    trades: events.flatMap((e) => (e.kind === "buy" ? [{ buy: e.id, sell: e.trade.exit_date ? sellId(e.trade) : null, ...e.line, from: at(e.line.from), to: at(e.line.to) }] : [])),
  }
}

const WEEKDAY = "일월화수목금토"

/** The bar under the pointer, else the chosen event's, else the last one in view. Two lines on a phone, one beside the ranges above that; a whole sentence for a screen reader. */
function Readout({ daily, bars, at, market, live }: { daily: Daily | null; bars: Bars | undefined; at: number; market: Market; live: boolean }) {
  const cell = (column: number[] | undefined) => priceText(column?.[at], market)
  const before = bars?.close[at - 1], close = bars?.close[at]
  const change = before && close ? (close / before - 1) * 100 : null
  const traded = bars?.volume[at] ? volumeText(bars.volume[at]) : "–"
  const [first, end] = [daily?.day[bars?.start[at] ?? -1], daily?.day[bars?.end[at] ?? -1]]
  const when = first == null || end == null ? "–"
    : bars?.unit === "day" ? `${dotted(end)} (${WEEKDAY[new Date(end * 86_400_000).getUTCDay()]})`
    : bars?.unit === "week" ? `${dotted(first)}–${dotted(end).slice(5)} 주봉` : `${dotted(end).slice(0, 7)} 월봉`
  return (
    <div>
      <p aria-live={live ? "polite" : "off"} className="sr-only">
        {bars && `${when} 시가 ${cell(bars.open)}, 고가 ${cell(bars.high)}, 저가 ${cell(bars.low)}, 종가 ${cell(bars.close)}, 등락률 ${pct(change, 2)}, 거래량 ${traded}`}
      </p>
      <div aria-hidden className="flex min-h-10 flex-wrap content-center items-baseline gap-x-3 gap-y-0.5 text-xs tabular-nums sm:min-h-6">
        <span className="text-muted-foreground">{when}</span>
        <span className="max-sm:order-last max-sm:w-full">
          {([["시", bars?.open], ["고", bars?.high], ["저", bars?.low]] as const).map(([label, column]) => (
            <span key={label} className="me-2"><span className="text-muted-foreground">{label} </span>{cell(column)}</span>
          ))}
          <span className="sm:hidden"><span className="text-muted-foreground">거래량 </span>{traded}</span>
        </span>
        <span><span className="text-muted-foreground">종 </span><span className="font-semibold">{cell(bars?.close)}</span> <Signed value={change} digits={2} /></span>
        <span className="hidden sm:inline"><span className="text-muted-foreground">거래량 </span>{traded}</span>
      </div>
    </div>
  )
}
