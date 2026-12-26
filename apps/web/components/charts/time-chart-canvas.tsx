"use client"

import {
  AreaSeries, BaselineSeries, createChart, LineSeries, LineStyle, PriceScaleMode, type IChartApi, type ISeriesApi, type LineWidth, type SeriesType, type UTCTimestamp,
} from "lightweight-charts"
import { useEffect, useRef } from "react"

import { pct } from "@/lib/format"
import { fallsFrom } from "@/lib/ranges"

import { Bands, stretchesOf } from "./bands"
import { baseOptions, ink, useThemeClass, written } from "./canvas"
import { markOn, paneName, startLine } from "./marks"
import { formatOf, since, type TimeSeries } from "./series"
import type { PlotProps } from "./time-chart"
import type { Handle } from "./use-timeline"

const MODES = { linear: PriceScaleMode.Normal, log: PriceScaleMode.Logarithmic, percent: PriceScaleMode.Percentage, growth: PriceScaleMode.Logarithmic } as const
const STYLES = { dashed: LineStyle.Dashed, dotted: LineStyle.Dotted, long: LineStyle.LargeDashed, sparse: LineStyle.SparseDotted } as const
const GLIDE = 320 // ms
const PLACE = 0.01 // The library takes the bar at or left of the edge as 0%: a hair past the first day makes that the first day.

const style = (s: TimeSeries, width = s.width ?? 2) => ({
  lineWidth: width as LineWidth, lineStyle: s.dash ? STYLES[s.dash] : LineStyle.Solid, priceLineVisible: false, lastValueVisible: false, crosshairMarkerRadius: 4,
})

function add(chart: IChartApi, s: TimeSeries, formatter: (value: number) => string): ISeriesApi<SeriesType> {
  const { range } = s, line = { ...style(s), priceFormat: written(formatter), ...(range && { autoscaleInfoProvider: () => ({ priceRange: { minValue: range[0], maxValue: range[1] } }) }) }
  if (s.base != null) {
    const [up, down] = [ink("--up"), ink("--down")]
    return chart.addSeries(BaselineSeries, {
      ...line, baseValue: { type: "price", price: s.base }, topLineColor: up, topFillColor1: ink("--up", 0.22), topFillColor2: ink("--up", 0.04),
      bottomLineColor: down, bottomFillColor1: ink("--down", 0.04), bottomFillColor2: ink("--down", 0.22),
    }, s.pane)
  }
  if (s.area) return chart.addSeries(AreaSeries, { ...line, lineColor: ink(s.color), topColor: ink(s.color, 0.24), bottomColor: ink(s.color, 0.02) }, s.pane)
  return chart.addSeries(LineSeries, { ...line, color: ink(s.color) }, s.pane)
}

/** The same line in a pane below, hanging from zero; the main one is filled. */
function addFall(chart: IChartApi, s: TimeSeries, pane: number, main: boolean): ISeriesApi<SeriesType> {
  const color = ink(s.color), fill = main ? 1 : 0
  return chart.addSeries(BaselineSeries, {
    ...style(s, 1), priceFormat: written((value) => pct(value, 0)), baseValue: { type: "price", price: 0 },
    topLineColor: color, topFillColor1: ink(s.color, 0), topFillColor2: ink(s.color, 0), bottomLineColor: color, bottomFillColor1: ink(s.color, 0.05 * fill), bottomFillColor2: ink(s.color, 0.22 * fill),
  }, pane)
}

export default function TimeChartCanvas({ timeline, series, format, scale = "linear", shade, tint = "--up", mark, falls = false }: Omit<PlotProps, "label" | "className">) {
  const box = useRef<HTMLDivElement>(null)
  const theme = useThemeClass()
  const { dates, last, chart: handle } = timeline
  const latest = useRef({ timeline, series }), refill = useRef<(() => void) | null>(null)
  useEffect(() => { latest.current = { timeline, series } })
  // Other lines or another theme build the chart again, where the reader was; other values only refill it.
  const look = JSON.stringify(series.map((s) => [s.key, s.label, s.color, s.width, s.dash, s.area, s.base, s.pane, s.format, s.range]))
  useEffect(() => refill.current?.(), [series])

  useEffect(() => {
    const root = box.current
    if (!root) return
    // Every drawing has an element of its own. The one before it stays underneath until the new one has painted, so nothing flickers.
    const element = root.appendChild(document.createElement("div"))
    element.className = "absolute inset-0"
    const base = baseOptions(), { series } = latest.current
    const chart = createChart(element, {
      ...base, rightPriceScale: { ...base.rightPriceScale, scaleMargins: { top: 0.08, bottom: 0.06 } },
      localization: { ...base.localization, percentageFormatter: (value: number) => pct(value, 0) },
    })
    const time = chart.timeScale(), times = dates.map((day) => (Date.parse(day) / 1000) as UTCTimestamp)
    const points = (values: (number | null)[]) => values.map((value, i) => (value == null ? { time: times[i]! } : { time: times[i]!, value }))
    const valuesOf = (i: number) => latest.current.series[i]!.values
    const first = () => Math.max(0, Math.floor(time.getVisibleLogicalRange()?.from ?? 0))

    // The line that matters most, the widest or else the first, lies on top of the others.
    const main = series.reduce((best, s, i) => ((s.width ?? 2) > (series[best]!.width ?? 2) ? i : best), 0)
    const lines = series.map((s) => add(chart, s, formatOf(s.format ?? format)))
    const under = 1 + Math.max(0, ...series.map((s) => s.pane ?? 0)), measured = series.flatMap((s, i) => (s.pane ? [] : [i]))
    const below = falls ? measured.map((i) => addFall(chart, series[i]!, under, i === main)) : []
    lines[main]?.setSeriesOrder(measured.length - 1)
    below[measured.indexOf(main)]?.setSeriesOrder(measured.length - 1)
    // A pane made after another one's scale was set would inherit it, so the scales are set once all are there.
    const font = { family: getComputedStyle(document.body).fontFamily, color: ink("--muted-foreground") }
    const marked = mark ? dates.findIndex((day) => day >= mark.day) : -1
    chart.panes().forEach((pane, i) => {
      const [first] = pane.getSeries()
      pane.setStretchFactor(i ? 1 : 3)
      first?.priceScale().applyOptions(i ? { mode: PriceScaleMode.Normal, scaleMargins: { top: 0.28, bottom: 0.1 } } : { mode: MODES[scale] })
      if (i) first?.attachPrimitive(paneName(i === under ? "고점 대비" : series.find((s) => s.pane === i)?.label ?? "", font))
      if (shade) first?.attachPrimitive(new Bands(stretchesOf(shade), ink(tint, 0.1)))
      if (marked >= 0) first?.attachPrimitive(markOn(marked, mark!.label, ink("--muted-foreground", 0.7), i ? undefined : font))
    })

    // Growth and falls are counted from the first day in view, so they are worked out again whenever that moves.
    const grows = scale === "growth", moving = grows || falls
    let filled: TimeSeries[] | null = null, begun = -1, drawn: (number | null)[][] = []
    const fill = (from: number) => {
      const other = filled !== latest.current.series
      if (!other && (from === begun || !moving)) return
      if (other || grows) {
        drawn = latest.current.series.map((s) => (grows && !s.pane ? since(s.values, from) : s.values))
        lines.forEach((line, i) => line.setData(points(drawn[i]!)))
      }
      below.forEach((line, i) => line.setData(points(fallsFrom(valuesOf(measured[i]!), from))))
      filled = latest.current.series
      begun = from
    }
    fill(latest.current.timeline.view.from)

    if (grows || scale === "percent") lines[0]?.attachPrimitive(startLine(() => drawn[0]!.slice(first()).find((value) => value != null), ink("--muted-foreground", 0.55)))

    let gliding = 0, frame = 0
    const stop = () => { cancelAnimationFrame(gliding); gliding = 0 }
    const place = (from: number, to: number) => time.setVisibleLogicalRange({ from: from + PLACE, to })
    const show: Handle["show"] = (from, to, jump) => {
      stop()
      const now = time.getVisibleLogicalRange()
      if (jump || !now || !element.clientWidth || matchMedia("(prefers-reduced-motion: reduce)").matches) return place(from, to)
      const began = performance.now()
      const step = (at: number) => {
        const done = Math.min(1, Math.max(0, at - began) / GLIDE), eased = 1 - (1 - done) ** 3
        gliding = done < 1 ? requestAnimationFrame(step) : 0
        time.setVisibleLogicalRange({ from: now.from + (from + PLACE - now.from) * eased, to: now.to + (to - now.to) * eased })
      }
      gliding = requestAnimationFrame(step)
    }
    const point = (day: number | null) => {
      const at = day == null ? -1 : drawn.findIndex((values) => values[day] != null)
      if (day == null || at < 0) chart.clearCrosshairPosition()
      else chart.setCrosshairPosition(drawn[at]![day]!, times[day]!, lines[at]!)
    }
    // With every day in view there is nowhere to drag to: a finger moving sideways then reads values instead.
    let whole = false
    const watch = () => {
      const range = time.getVisibleLogicalRange()
      if (!range || !element.clientWidth) return
      const all = range.from < 1 && range.to > last - 1
      if (all !== whole) chart.applyOptions({ handleScroll: { horzTouchDrag: !(whole = all) } })
      if (moving) frame ||= requestAnimationFrame(() => { frame = 0; fill(first()) })
      if (!gliding) latest.current.timeline.moved(first(), Math.min(last, Math.floor(range.to + PLACE)))
    }
    const { view } = latest.current.timeline
    place(view.from, view.to)
    watch()
    time.subscribeVisibleLogicalRangeChange(watch)
    time.subscribeSizeChange((width) => latest.current.timeline.setWidth(width))
    chart.subscribeCrosshairMove(({ logical }) => latest.current.timeline.setPoint(logical == null || logical < 0 || logical > last ? null : logical))

    // A finger: at full range it reads values as it moves, a tap reads the day under it, and a tap elsewhere ends that.
    const touch = (event: PointerEvent, away = false) => {
      const at = away ? null : time.coordinateToLogical(event.clientX - element.getBoundingClientRect().left)
      const day = at == null ? null : Math.min(last, Math.max(first(), Math.round(at)))
      latest.current.timeline.setPoint(day)
      point(day)
    }
    let pressed = { x: 0, y: 0 }
    const onDown = (event: PointerEvent) => { stop(); pressed = { x: event.clientX, y: event.clientY } }
    const onMove = (event: PointerEvent) => { if (event.pointerType !== "mouse" && whole) touch(event) }
    const onUp = (event: PointerEvent) => { if (event.pointerType !== "mouse" && Math.hypot(event.clientX - pressed.x, event.clientY - pressed.y) < 6) touch(event) }
    const onElsewhere = (event: PointerEvent) => { if (event.pointerType !== "mouse" && !element.contains(event.target as Node)) touch(event, true) }
    element.addEventListener("pointerdown", onDown)
    element.addEventListener("pointermove", onMove)
    element.addEventListener("pointerup", onUp)
    element.addEventListener("pointercancel", (event) => touch(event, true)) // the finger turned out to be scrolling the page
    document.addEventListener("pointerdown", onElsewhere)

    // Built while hidden (a closed tab), the chart has no width and forgets its range: set it once it can be seen.
    let seen = element.clientWidth > 0
    const size = new ResizeObserver(() => {
      if (seen || !element.clientWidth) return
      seen = true
      requestAnimationFrame(() => place(latest.current.timeline.view.from, latest.current.timeline.view.to))
    })
    size.observe(element)

    refill.current = () => fill(first())
    handle.current = { show, point, picture: () => { const canvas = chart.takeScreenshot(); return { canvas, ratio: canvas.width / element.clientWidth } } }
    return () => {
      stop()
      cancelAnimationFrame(frame)
      size.disconnect()
      document.removeEventListener("pointerdown", onElsewhere)
      refill.current = handle.current = null
      element.style.pointerEvents = "none"
      setTimeout(() => { chart.remove(); element.remove() }, 60)
    }
  }, [dates, last, look, format, scale, shade, tint, mark, falls, handle, theme])

  return <div ref={box} className="relative size-full touch-pan-y" />
}
