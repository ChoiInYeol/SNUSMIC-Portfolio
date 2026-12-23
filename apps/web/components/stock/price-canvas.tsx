"use client"

import { CandlestickSeries, createChart, HistogramSeries, LineSeries, LineStyle, TickMarkType, type IChartApi, type ISeriesApi, type Time } from "lightweight-charts"
import { useEffect, useRef } from "react"

import { baseOptions, ink, isoDay, useThemeClass } from "@/components/charts/canvas"
import type { Bars } from "@/lib/bars"
import { num } from "@/lib/format"
import type { Market } from "@/lib/schemas"

import { MarkLayer, type Marks } from "./marks"

export type PriceHandle = { show: (from: number, to: number) => void; point: (bar: number | null) => void }

type Props = {
  bars: Bars
  /** One ISO date a bar. */
  dates: string[]
  market: Market
  /** The 50- and 200-day averages on each bar's last day. */
  averages: (number | null)[][]
  marks: Marks
  view: { from: number; to: number }
  handle: React.RefObject<PriceHandle | null>
  /** The bar under the pointer, and the events whose mark it touches. */
  onPoint: (bar: number | null, over: string[]) => void
  onPick: (ids: string[]) => void
  onView: (from: number, to: number, dragged: boolean) => void
}

const VOLUME_HEIGHT = 64
const AVERAGES = [{ color: "--foreground", alpha: 0.75, lineWidth: 1 }, { color: "--muted-foreground", alpha: 0.55, lineWidth: 2 }] as const

/** 2026, 3월, 12.24. A day is named with its month, and only where a bar is a day. */
function tick(time: Time, type: TickMarkType, unit: Bars["unit"]): string {
  const [year, month, day] = isoDay(time).split("-").map(Number)
  return type === TickMarkType.Year ? `${year}` : type === TickMarkType.Month ? `${month}월` : unit === "day" ? `${month}.${day}` : ""
}

type Parts = {
  chart: IChartApi; candles: ISeriesApi<"Candlestick">; volume: ISeriesApi<"Histogram">; lines: ISeriesApi<"Line">[]
  layer: MarkLayer; show: PriceHandle["show"]; filled: boolean
}

export default function PriceCanvas(props: Props) {
  const { bars, dates, market, averages, marks, handle } = props, { stop } = marks
  const box = useRef<HTMLDivElement>(null)
  const parts = useRef<Parts | null>(null)
  const theme = useThemeClass()
  const latest = useRef(props)
  useEffect(() => { latest.current = props })

  // Another theme means other colours, which the library takes only once: the chart is built again where the reader was.
  useEffect(() => {
    const element = box.current!, base = baseOptions(), digits = market === "US" ? 2 : 0
    const priceFormat = { type: "custom", minMove: digits ? 0.01 : 1, formatter: (value: number) => num(value, digits) } as const
    const quiet = { priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false } as const
    const chart = createChart(element, {
      ...base, rightPriceScale: { ...base.rightPriceScale, scaleMargins: { top: 0.05, bottom: 0.05 } },
      timeScale: { ...base.timeScale, tickMarkFormatter: (time: Time, type: TickMarkType) => tick(time, type, latest.current.bars.unit), tickMarkMaxCharacterLength: 6 },
    })
    const [up, down] = [ink("--up"), ink("--down")]
    const lines = AVERAGES.map((a) => chart.addSeries(LineSeries, { ...quiet, priceFormat, color: ink(a.color, a.alpha), lineWidth: a.lineWidth }))
    const candles = chart.addSeries(CandlestickSeries, {
      upColor: up, downColor: down, wickUpColor: up, wickDownColor: down, borderVisible: false, priceLineVisible: false, priceFormat,
    })
    // The readout says how many shares were traded; the pane shows only on which days it was many.
    const volume = chart.addSeries(HistogramSeries, { ...quiet, priceFormat: { type: "custom", minMove: 1, formatter: () => "" } }, 1)
    volume.priceScale().applyOptions({ scaleMargins: { top: 0.15, bottom: 0 } })
    chart.panes()[1]!.setHeight(VOLUME_HEIGHT)
    const layer = new MarkLayer({
      call: ink("--highlight-foreground"), callSoft: ink("--highlight-foreground", 0.45), callFill: ink("--highlight"), callEdge: ink("--highlight-foreground", 0.35),
      model: ink("--primary"), modelSoft: ink("--primary", 0.55), text: ink("--muted-foreground"), paper: ink("--background"),
    }, getComputedStyle(document.body).fontFamily)
    candles.attachPrimitive(layer)

    let current = true // the label on the scale names today's price, and only while today is in view
    const time = chart.timeScale(), listening = new AbortController()
    let pressed = false // the window also moves when data or a range is set; only a hand makes it the reader's own
    element.addEventListener("pointerdown", () => { pressed = true }, { capture: true, signal: listening.signal })
    for (const end of ["pointerup", "pointercancel"]) window.addEventListener(end, () => { pressed = false }, { signal: listening.signal })
    time.subscribeVisibleLogicalRangeChange((range) => {
      const last = latest.current.bars.end.length - 1
      if (range && range.to >= last - 0.5 !== current) candles.applyOptions({ lastValueVisible: (current = !current) })
      if (range) latest.current.onView(Math.min(last, Math.max(0, Math.ceil(range.from))), Math.min(last, Math.floor(range.to)), pressed)
    })
    chart.subscribeCrosshairMove(({ logical, point, paneIndex }) => {
      const over = point && paneIndex === 0 ? layer.at(point.x, point.y) : []
      layer.hover(over[0] ?? "")
      latest.current.onPoint(logical == null || logical < 0 || logical >= latest.current.bars.end.length ? null : logical, over)
    })
    chart.subscribeClick(({ point, paneIndex }) => latest.current.onPick(point && paneIndex === 0 ? layer.at(point.x, point.y) : []))
    const show = (from: number, to: number) => time.setVisibleLogicalRange({ from: from - 0.5, to: to + 0.5 })
    parts.current = { chart, candles, volume, lines, layer, show, filled: false }
    handle.current = {
      show,
      point: (bar) => {
        const { bars: now, dates: days } = latest.current
        if (bar == null) chart.clearCrosshairPosition()
        else chart.setCrosshairPosition(now.close[bar]!, days[bar]!, candles)
      },
    }
    return () => { listening.abort(); handle.current = parts.current = null; chart.remove() }
  }, [theme, market, handle])

  useEffect(() => {
    const p = parts.current
    if (!p) return
    const calm = ink("--chart-muted", 0.6)
    p.candles.setData(dates.map((time, i) => ({ time, open: bars.open[i]!, high: bars.high[i]!, low: bars.low[i]!, close: bars.close[i]! })))
    p.volume.setData(dates.map((time, i) => ({ time, value: bars.volume[i]!, color: calm })))
    p.lines.forEach((line, k) => line.setData(dates.map((time, i) => { const value = averages[k]![i]; return value == null ? { time } : { time, value } })))
    if (!p.filled) p.show(latest.current.view.from, latest.current.view.to)
    p.filled = true
  }, [theme, market, bars, dates, averages])

  useEffect(() => { parts.current?.layer.set(marks, bars) }, [theme, market, marks, bars])

  useEffect(() => {
    const p = parts.current
    if (!p || stop == null) return
    const line = p.candles.createPriceLine({ price: stop, color: ink("--primary"), lineWidth: 1, lineStyle: LineStyle.LargeDashed, axisLabelVisible: true, title: "" })
    return () => { if (parts.current === p) p.candles.removePriceLine(line) }
  }, [theme, market, stop])

  return <div ref={box} className="size-full" />
}
