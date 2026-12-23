import type { IChartApi, IPrimitivePaneView, ISeriesPrimitive, Logical, SeriesAttachedParameter, Time } from "lightweight-charts"

/** Shades stretches of the time axis behind a series, from top to bottom. `stretches` are first and last bar indices. */
export class Bands implements ISeriesPrimitive<Time> {
  private chart: IChartApi | null = null
  private readonly view: IPrimitivePaneView

  constructor(stretches: [number, number][], color: string) {
    this.view = {
      zOrder: () => "bottom",
      renderer: () => ({
        draw: (target) => target.useBitmapCoordinateSpace(({ context, bitmapSize, horizontalPixelRatio }) => {
          const time = this.chart?.timeScale()
          if (!time) return
          const half = time.options().barSpacing / 2
          context.fillStyle = color
          for (const [from, to] of stretches) {
            const left = time.logicalToCoordinate(from as Logical), right = time.logicalToCoordinate(to as Logical)
            if (left == null || right == null) continue
            const x = Math.round((left - half) * horizontalPixelRatio)
            context.fillRect(x, 0, Math.max(1, Math.round((right + half) * horizontalPixelRatio) - x), bitmapSize.height)
          }
        }),
      }),
    }
  }

  attached({ chart }: SeriesAttachedParameter<Time>) { this.chart = chart as IChartApi }
  detached() { this.chart = null }
  paneViews() { return [this.view] }
}

/** Runs of 1 in a list of 0 and 1, as first and last index. */
export function stretchesOf(on: number[]): [number, number][] {
  const out: [number, number][] = []
  on.forEach((held, i) => {
    if (!held) return
    const last = out.at(-1)
    if (last && last[1] === i - 1) last[1] = i
    else out.push([i, i])
  })
  return out
}
