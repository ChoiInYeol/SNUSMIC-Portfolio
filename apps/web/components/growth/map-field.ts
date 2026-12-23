import type { Place } from "@/lib/closeness"

const CELL = 0.125, SPREAD = 0.75 // units: one cell, and how far a node colours around it
const REACH = (3 * SPREAD) / CELL, FALL = -0.5 * (CELL / SPREAD) ** 2

type Rgb = [number, number, number]

/**
 * The soft colour behind the nodes: every cell takes the mean of the nodes around it, the near ones counting most, and
 * fades where there are none. So a place says how its neighbourhood did, not how one node did.
 */
export function createField(home: Place[], half: { x: number; y: number }) {
  const left = -half.x - 3 * SPREAD, top = -half.y - 3 * SPREAD, across = Math.ceil((-2 * left) / CELL), down = Math.ceil((-2 * top) / CELL)
  const canvas = Object.assign(document.createElement("canvas"), { width: across, height: down }), brush = canvas.getContext("2d")!, image = brush.createImageData(across, down)
  const weight = new Float32Array(across * down), sum = new Float32Array(across * down), bell = new Float32Array(across)
  return {
    canvas, left, top, width: across * CELL, height: down * CELL,
    /** `share` is how much each node counts, 0 to 1; `color` turns a mean into a colour; `most` is the alpha where nodes are dense. */
    paint(x: Float64Array, y: Float64Array, values: Float64Array, share: (i: number) => number, color: (mean: number) => Rgb, most: number) {
      weight.fill(0); sum.fill(0)
      home.forEach((_, i) => {
        const part = share(i), cx = (x[i]! - left) / CELL, cy = (y[i]! - top) / CELL
        if (part < 0.01) return
        const first = Math.max(0, Math.ceil(cx - REACH)), last = Math.min(across - 1, cx + REACH)
        for (let col = first; col <= last; col++) bell[col] = Math.exp(FALL * (col - cx) ** 2)
        for (let row = Math.max(0, Math.ceil(cy - REACH)); row <= Math.min(down - 1, cy + REACH); row++) {
          const own = part * Math.exp(FALL * (row - cy) ** 2)
          for (let col = first, at = row * across + first; col <= last; col++, at++) { const w = own * bell[col]!; weight[at]! += w; sum[at]! += w * values[i]! }
        }
      })
      for (let at = 0; at < weight.length; at++) {
        const w = weight[at]!
        if (w < 0.002) { image.data[4 * at + 3] = 0; continue }
        const [r, g, b] = color(sum[at]! / w)
        image.data[4 * at] = r; image.data[4 * at + 1] = g; image.data[4 * at + 2] = b; image.data[4 * at + 3] = most * (1 - Math.exp(-1.1 * w))
      }
      brush.putImageData(image, 0, 0)
    },
  }
}
