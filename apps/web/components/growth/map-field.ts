import type { Place } from "@/lib/closeness"

const CELL = 0.125, SPREAD = 0.8 // units: one cell, and how far a node colours around it
const REACH = (3 * SPREAD) / CELL, FALL = -0.5 * (CELL / SPREAD) ** 2

type Rgb = [number, number, number]

/**
 * The glow behind the nodes: every cell takes the mean of the nodes around it, the near ones counting most. It is strong
 * where they were far from the KOSPI and there are many of them, and nothing where they were level with it.
 */
export function createField(home: Place[], half: { x: number; y: number }) {
  const left = -half.x - 3 * SPREAD, top = -half.y - 3 * SPREAD, across = Math.ceil((-2 * left) / CELL), down = Math.ceil((-2 * top) / CELL)
  const canvas = Object.assign(document.createElement("canvas"), { width: across, height: down }), brush = canvas.getContext("2d")!, image = brush.createImageData(across, down)
  const weight = new Float32Array(across * down), sum = new Float32Array(across * down), bell = new Float32Array(across)
  return {
    canvas, left, top, width: across * CELL, height: down * CELL,
    /** `share` is how much each node counts, 0 to 1; `shown` its value from -1 to 1; `ways` the colours of the two ends. */
    paint(x: Float64Array, y: Float64Array, shown: Float64Array, share: (i: number) => number, ways: { up: Rgb; down: Rgb }) {
      weight.fill(0); sum.fill(0)
      home.forEach((_, i) => {
        const part = share(i), cx = (x[i]! - left) / CELL, cy = (y[i]! - top) / CELL
        if (part < 0.01) return
        const first = Math.max(0, Math.ceil(cx - REACH)), last = Math.min(across - 1, cx + REACH)
        for (let col = first; col <= last; col++) bell[col] = Math.exp(FALL * (col - cx) ** 2)
        for (let row = Math.max(0, Math.ceil(cy - REACH)); row <= Math.min(down - 1, cy + REACH); row++) {
          const own = part * Math.exp(FALL * (row - cy) ** 2)
          for (let col = first, at = row * across + first; col <= last; col++, at++) { const w = own * bell[col]!; weight[at]! += w; sum[at]! += w * shown[i]! }
        }
      })
      for (let at = 0; at < weight.length; at++) {
        const w = weight[at]!, mean = w < 0.002 ? 0 : sum[at]! / w, [r, g, b] = mean > 0 ? ways.up : ways.down
        image.data[4 * at] = r; image.data[4 * at + 1] = g; image.data[4 * at + 2] = b
        image.data[4 * at + 3] = 255 * Math.min(1, Math.abs(mean)) ** 0.8 * (1 - Math.exp(-0.9 * w)) // the canvas is drawn faintly, so its full range here keeps the fades smooth
      }
      brush.putImageData(image, 0, 0)
    },
  }
}
