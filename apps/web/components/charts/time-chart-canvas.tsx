"use client"

import {
  AreaSeries, BaselineSeries, createChart, LineSeries, LineStyle, PriceScaleMode, type IChartApi, type ISeriesApi, type LineWidth, type SeriesType,
} from "lightweight-charts"
import { useTheme } from "next-themes"
import { useEffect, useRef } from "react"

import { Bands, stretchesOf } from "./bands"
import { baseOptions, ink } from "./canvas"
import { formatOf, type Handle, type TimeChartProps, type TimeSeries } from "./time-chart"

const MODES = { linear: PriceScaleMode.Normal, log: PriceScaleMode.Logarithmic, percent: PriceScaleMode.Percentage } as const
const STYLES = { dashed: LineStyle.Dashed, dotted: LineStyle.Dotted } as const

function add(chart: IChartApi, s: TimeSeries): ISeriesApi<SeriesType> {
  const line = { lineWidth: (s.width ?? 2) as LineWidth, lineStyle: s.dash ? STYLES[s.dash] : LineStyle.Solid, priceLineVisible: false, lastValueVisible: false, crosshairMarkerRadius: 4 }
  if (s.base != null) {
    const [up, down] = [ink("--up"), ink("--down")]
    return chart.addSeries(BaselineSeries, {
      ...line, baseValue: { type: "price", price: s.base }, topLineColor: up, topFillColor1: ink("--up", 0.22), topFillColor2: ink("--up", 0.04),
      bottomLineColor: down, bottomFillColor1: ink("--down", 0.04), bottomFillColor2: ink("--down", 0.22),
    })
  }
  if (s.area) return chart.addSeries(AreaSeries, { ...line, lineColor: ink(s.color), topColor: ink(s.color, 0.24), bottomColor: ink(s.color, 0.02) })
  return chart.addSeries(LineSeries, { ...line, color: ink(s.color) })
}

type Props = Pick<TimeChartProps, "dates" | "series" | "format"> & {
  scale: NonNullable<TimeChartProps["scale"]>
  shade?: number[]
  view: { from: number; to: number }
  handle: React.RefObject<Handle | null>
  onPoint: (index: number | null) => void
  onView: (from: number, to: number, dragged: boolean) => void
}

export default function TimeChartCanvas({ dates, series, format, scale, shade, view, handle, onPoint, onView }: Props) {
  const box = useRef<HTMLDivElement>(null)
  const { resolvedTheme } = useTheme()
  // The chart is built again for new data or another theme; it then opens where the reader was.
  const latest = useRef({ view, onPoint, onView })
  useEffect(() => { latest.current = { view, onPoint, onView } })

  useEffect(() => {
    const element = box.current
    if (!element) return
    const base = baseOptions()
    const chart = createChart(element, {
      ...base,
      rightPriceScale: { ...base.rightPriceScale, mode: MODES[scale], scaleMargins: { top: 0.08, bottom: 0.06 } },
      localization: { ...base.localization, priceFormatter: formatOf(format) },
    })
    const lines = series.map((s) => {
      const line = add(chart, s)
      line.setData(dates.map((time, i) => { const value = s.values[i]; return value == null ? { time } : { time, value } }))
      return line
    })
    if (shade) lines[0]?.attachPrimitive(new Bands(stretchesOf(shade), ink("--up", 0.1)))
    const time = chart.timeScale(), last = dates.length - 1
    let moving = false
    const show = (from: number, to: number) => {
      moving = true
      time.setVisibleLogicalRange({ from: from - 0.5, to: to + 0.5 })
      requestAnimationFrame(() => { moving = false })
    }
    show(latest.current.view.from, latest.current.view.to)
    time.subscribeVisibleLogicalRangeChange((range) => {
      if (range) latest.current.onView(Math.max(0, Math.ceil(range.from)), Math.min(last, Math.floor(range.to)), !moving)
    })
    chart.subscribeCrosshairMove(({ logical }) => latest.current.onPoint(logical == null || logical < 0 || logical > last ? null : logical))
    handle.current = {
      show,
      point: (index) => {
        const line = index == null ? undefined : lines.find((_, i) => series[i]!.values[index] != null)
        if (index == null || !line) return chart.clearCrosshairPosition()
        chart.setCrosshairPosition(series[lines.indexOf(line)]!.values[index]!, dates[index]!, line)
      },
    }
    return () => { handle.current = null; chart.remove() }
  }, [dates, series, format, scale, shade, handle, resolvedTheme])

  return <div ref={box} className="size-full" />
}
