import type { IChartApi, IPrimitivePaneView, ISeriesApi, ISeriesPrimitive, Logical, SeriesAttachedParameter, SeriesType, Time } from "lightweight-charts"

type Scope = { context: CanvasRenderingContext2D; width: number; height: number; x: (index: number) => number | null; y: (value: number) => number | null; ratio: number }

/** A primitive that draws straight on the plot, in device pixels. */
class Drawn implements ISeriesPrimitive<Time> {
  private chart: IChartApi | null = null
  private series: ISeriesApi<SeriesType> | null = null
  private readonly view: IPrimitivePaneView

  constructor(draw: (scope: Scope) => void) {
    this.view = {
      zOrder: () => "normal",
      renderer: () => ({
        draw: (target) => target.useBitmapCoordinateSpace(({ context, bitmapSize, horizontalPixelRatio, verticalPixelRatio }) => {
          const time = this.chart?.timeScale(), series = this.series
          if (!time || !series) return
          const scaled = (value: number | null, ratio: number) => (value == null ? null : Math.round(value * ratio))
          draw({
            context, width: bitmapSize.width, height: bitmapSize.height, ratio: horizontalPixelRatio,
            x: (index) => scaled(time.logicalToCoordinate(index as Logical), horizontalPixelRatio), y: (value) => scaled(series.priceToCoordinate(value), verticalPixelRatio),
          })
        }),
      }),
    }
  }

  attached({ chart, series }: SeriesAttachedParameter<Time>) { this.chart = chart as IChartApi; this.series = series }
  detached() { this.chart = this.series = null }
  paneViews() { return [this.view] }
}

export type Mark = { day: string; label: string }
type Font = { family: string; color: string }

/** A day pointed out by a dashed hairline, with a word at its top where `font` is given. */
export const markOn = (at: number, label: string, color: string, font?: Font) => new Drawn(({ context, width, height, x, ratio }) => {
  const left = x(at)
  if (left == null || left < 0 || left > width) return
  context.lineWidth = Math.max(1, Math.floor(ratio))
  context.strokeStyle = color
  context.setLineDash([4 * ratio, 4 * ratio])
  context.beginPath()
  context.moveTo(left + 0.5, 0)
  context.lineTo(left + 0.5, height)
  context.stroke()
  if (!font) return
  context.font = `${11 * ratio}px ${font.family}`
  context.fillStyle = font.color
  context.textBaseline = "top"
  context.textAlign = left + context.measureText(label).width + 6 * ratio > width ? "right" : "left"
  context.fillText(label, left + (context.textAlign === "left" ? 5 : -5) * ratio, 4 * ratio)
})

/** What the plot below the first one shows, in its corner. */
export const paneName = (name: string, font: Font) => new Drawn(({ context, ratio }) => {
  context.font = `${11 * ratio}px ${font.family}`
  context.fillStyle = font.color
  context.textBaseline = "top"
  context.textAlign = "left"
  context.fillText(name, 0, 5 * ratio)
})

/** The level every line starts from when they are compared from the first day in view. */
export const startLine = (value: () => number | null | undefined, color: string) => new Drawn(({ context, width, y, ratio }) => {
  const start = value(), top = start == null ? null : y(start)
  if (top == null) return
  context.fillStyle = color
  context.fillRect(0, top, width, Math.max(1, Math.floor(ratio)))
})
