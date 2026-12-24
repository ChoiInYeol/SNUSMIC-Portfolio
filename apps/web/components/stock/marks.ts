import type {
  AutoscaleInfo, IChartApi, IPrimitivePaneRenderer, IPrimitivePaneView, ISeriesApi, ISeriesPrimitive, Logical, PrimitiveHoveredItem, SeriesAttachedParameter, Time,
} from "lightweight-charts"

import { crowd } from "@/lib/calls"

/** What is drawn over the candles, in bar indices and prices. An id names the same event in the chart, the strip and the list. */
type ReportMark = { id: string; at: number; below: boolean; label: string }
type TargetMark = { id: string; from: number; to: number; price: number; reached: boolean; label: string }
export type Marks = { reports: ReportMark[]; targets: TargetMark[]; selected: string }
type MarkColors = { call: string; callSoft: string; callFill: string; callEdge: string; text: string; paper: string }

type Box = { ids: string[]; left: number; top: number; right: number; bottom: number }
type Context = CanvasRenderingContext2D

const PILL = { height: 16, pad: 5, gap: 9, apart: 34 }
const FEW = 3 // up to this many targets in view are all written out
const ROOM = 0.8 // targets may take this much of the candles' own height, above and below; the chosen one more
const CHOSEN_ROOM = 3

/** Reports as labelled pills under their bar (a sell above it), their targets as dashed levels. */
export class MarkLayer implements ISeriesPrimitive<Time> {
  private chart: IChartApi | null = null
  private series: ISeriesApi<"Candlestick"> | null = null
  private request = () => {}
  private marks: Marks = { reports: [], targets: [], selected: "" }
  private bars: { high: number[]; low: number[]; close: number[] } = { high: [], low: [], close: [] }
  private boxes: Box[] = [] // what is drawn last comes first: it lies on top
  private hovered = ""
  private readonly views: IPrimitivePaneView[]

  constructor(private readonly colors: MarkColors, private readonly font: string) {
    const view = (zOrder: "bottom" | "top", draw: (c: Context, width: number, height: number) => void): IPrimitivePaneView => {
      const renderer: IPrimitivePaneRenderer = {
        draw: (target) => target.useMediaCoordinateSpace(({ context, mediaSize }) => {
          context.save()
          draw(context, mediaSize.width, mediaSize.height)
          context.restore()
        }),
      }
      return { zOrder: () => zOrder, renderer: () => renderer }
    }
    this.views = [view("bottom", this.drawTargets), view("top", this.drawSigns)]
  }

  attached({ chart, series, requestUpdate }: SeriesAttachedParameter<Time>) {
    this.chart = chart as IChartApi
    this.series = series as ISeriesApi<"Candlestick">
    this.request = requestUpdate
  }
  detached() { this.chart = this.series = null }
  paneViews() { return this.views }

  set(marks: Marks, bars: { high: number[]; low: number[]; close: number[] }) {
    this.marks = marks
    this.bars = bars
    this.request()
  }

  /** The events under a point of the price pane, in time order; the one under the pointer is drawn stronger. */
  at(x: number, y: number): string[] {
    return this.boxes.find((b) => x >= b.left && x <= b.right && y >= b.top && y <= b.bottom)?.ids ?? []
  }
  hover(id: string) {
    if (id === this.hovered) return
    this.hovered = id
    this.request()
  }
  hitTest(x: number, y: number): PrimitiveHoveredItem | null {
    const id = this.at(x, y)[0]
    return id === undefined ? null : { externalId: id, cursorStyle: "pointer", zOrder: "top" }
  }

  /** Candles keep the larger part of the pane; a target far away shows only when it is chosen. */
  autoscaleInfo(from: Logical, to: Logical): AutoscaleInfo | null {
    let low = Infinity, high = -Infinity
    for (let i = Math.max(0, Math.floor(from)); i <= Math.min(this.bars.high.length - 1, Math.ceil(to)); i++) {
      low = Math.min(low, this.bars.low[i]!)
      high = Math.max(high, this.bars.high[i]!)
    }
    if (high < low) return null
    const height = high - low || high * 0.02
    let [bottom, top] = [low, high]
    for (const t of this.marks.targets) {
      if (!this.isShown(t, from, to)) continue
      const room = height * (t.id === this.marks.selected ? CHOSEN_ROOM : ROOM)
      if (t.price > high + room || t.price < low - room) continue
      bottom = Math.min(bottom, t.price)
      top = Math.max(top, t.price)
    }
    const hanging = this.marks.reports.some((r) => r.below && r.at >= from && r.at <= to)
    return { priceRange: { minValue: bottom, maxValue: top }, margins: { above: 6, below: hanging ? PILL.height + PILL.gap : 0 } }
  }

  /** A target is drawn while its report is in view: without the report's mark, a line says nothing. */
  private isShown(t: TargetMark, from: number, to: number) {
    return t.id === this.marks.selected ? t.to >= from && t.from <= to : t.from >= from && t.from <= to
  }
  private shownTargets(): TargetMark[] {
    const range = this.chart?.timeScale().getVisibleLogicalRange()
    return range ? this.marks.targets.filter((t) => this.isShown(t, range.from, range.to)) : []
  }
  private x(index: number) { return this.chart?.timeScale().logicalToCoordinate(index as Logical) ?? null }
  private y(price: number) { return this.series?.priceToCoordinate(price) ?? null }

  private drawTargets = (c: Context) => {
    for (const t of this.shownTargets()) {
      const left = this.x(t.from), right = this.x(t.to), y = this.y(t.price)
      if (left == null || right == null || y == null) continue
      const chosen = t.id === this.marks.selected || t.id === this.hovered
      c.strokeStyle = chosen ? this.colors.call : this.colors.callSoft
      c.lineWidth = chosen ? 1.5 : 1
      c.setLineDash([4, 3])
      line(c, left, y, right, y)
      if (chosen) {
        const start = this.y(this.bars.close[t.from]!)
        if (start != null) line(c, left, start, left, y)
      }
      c.setLineDash([])
      if (t.reached) dot(c, right, y, chosen ? 3.5 : 2.5, c.strokeStyle, this.colors.paper)
    }
  }

  private drawSigns = (c: Context, width: number, height: number) => {
    this.boxes = []
    c.font = `600 10px ${this.font}`
    c.textAlign = "center"
    c.textBaseline = "middle"
    for (const below of [true, false]) {
      const seen = this.marks.reports.flatMap((r) => {
        const x = r.below === below ? this.x(r.at) : null
        return x == null || x < -PILL.apart || x > width + PILL.apart ? [] : [{ ...r, x }]
      })
      for (const [first, last] of crowd(seen.map((r) => r.x), PILL.apart)) this.drawPill(c, seen.slice(first, last + 1), below, width, height)
    }
    const targets = this.shownTargets(), strong = (t: TargetMark) => t.id === this.marks.selected || t.id === this.hovered
    const taken: Box[] = []
    for (const t of [...targets.filter(strong), ...(targets.length > FEW ? [] : targets.filter((t) => !strong(t)))]) this.drawLabel(c, t, strong(t), taken, width)
  }

  private drawPill(c: Context, group: (ReportMark & { x: number })[], below: boolean, width: number, height: number) {
    const chosen = group.find((r) => r.id === this.marks.selected)
    const text = chosen ? (group.length > 1 ? `${chosen.label} 외 ${group.length - 1}` : chosen.label) : group.length > 1 ? `${group.length}건` : group[0]!.label
    const w = Math.ceil(c.measureText(text).width) + PILL.pad * 2, middle = (group[0]!.x + group.at(-1)!.x) / 2
    const x = Math.min(Math.max(middle, w / 2 + 1), width - w / 2 - 1)
    // Clear of every candle the pill spans, not only its own.
    const at = Math.round((group[0]!.at + group.at(-1)!.at) / 2), reach = Math.ceil((w / 2 + 2) / this.chart!.timeScale().options().barSpacing)
    const span = (below ? this.bars.low : this.bars.high).slice(Math.max(0, at - reach), at + reach + 1)
    const edge = this.y(below ? Math.min(...span) : Math.max(...span)), own = this.y((below ? this.bars.low : this.bars.high)[at]!)
    if (edge == null || own == null) return
    const top = below ? Math.min(edge + PILL.gap, height - PILL.height - 1) : Math.max(edge - PILL.gap - PILL.height, 1)
    const strong = chosen || group.some((r) => r.id === this.hovered)
    c.strokeStyle = strong ? this.colors.call : this.colors.callEdge
    c.lineWidth = 1
    const from = below ? own + 2 : own - 2, to = below ? top : top + PILL.height
    if (below ? to > from : from > to) line(c, x, from, x, to)
    c.beginPath()
    c.roundRect(x - w / 2, top, w, PILL.height, 4)
    c.fillStyle = chosen ? this.colors.call : this.colors.callFill
    c.fill()
    c.stroke()
    c.fillStyle = chosen ? this.colors.callFill : this.colors.call
    c.fillText(text, x, top + PILL.height / 2 + 0.5)
    this.boxes.unshift({ ids: group.map((r) => r.id), left: x - w / 2 - 3, right: x + w / 2 + 3, top: top - 4, bottom: top + PILL.height + 4 })
  }

  /** The target in words, on its line. One beyond the pane is named at the edge it lies past, but only when chosen. */
  private drawLabel(c: Context, t: TargetMark, strong: boolean, taken: Box[], width: number) {
    const left = this.x(t.from), y = this.y(t.price)
    if (left == null || y == null || (y < 0 && !strong)) return
    const text = y < 0 ? `${t.label} ↑` : t.label
    c.textAlign = "left"
    c.font = `${strong ? 600 : 500} 11px ${this.font}`
    const w = c.measureText(text).width, x = Math.min(Math.max(left, 0) + 5, width - w - 6), at = y < 16 ? Math.max(y, 0) + 10 : y - 9
    const box = { ids: [], left: x - 4, right: x + w + 4, top: at - 8, bottom: at + 8 }
    if (taken.some((b) => box.left < b.right && box.right > b.left && box.top < b.bottom && box.bottom > b.top)) return
    taken.push(box)
    this.write(c, text, x, at, strong ? this.colors.call : this.colors.text)
  }
  private write(c: Context, text: string, x: number, y: number, color: string) {
    c.lineJoin = "round"
    c.lineWidth = 4
    c.strokeStyle = this.colors.paper
    c.fillStyle = color
    c.strokeText(text, x, y)
    c.fillText(text, x, y)
  }
}

function line(c: Context, x1: number, y1: number, x2: number, y2: number) {
  c.beginPath()
  c.moveTo(x1, y1)
  c.lineTo(x2, y2)
  c.stroke()
}

function dot(c: Context, x: number, y: number, r: number, fill: string, ring: string) {
  c.beginPath()
  c.arc(x, y, r + 1.5, 0, 2 * Math.PI)
  c.fillStyle = ring
  c.fill()
  c.beginPath()
  c.arc(x, y, r, 0, 2 * Math.PI)
  c.fillStyle = fill
  c.fill()
}
