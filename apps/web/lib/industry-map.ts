/** Where an industry sits on the map, in % of the plot, how it moves from week to week, and which names fit beside the dots. */
export type Point = { x: number; y: number }

export const xOf = (rs: number) => 4 + 0.92 * rs
const BEND = 10, LIMIT = 45 // most months change RS by less than 10; a few by 40 or more. Both should be readable.
export const yOf = (change: number) => 50 - (45 * Math.asinh(Math.max(-LIMIT, Math.min(LIMIT, change)) / BEND)) / Math.asinh(LIMIT / BEND)
/** Diameter in px: the area stands for the number of shares. Whole pixels, or a small dot is drawn as an egg. */
export const sizeOf = (stocks: number, small = false) => (small ? Math.max(7, Math.round(3 * Math.sqrt(stocks))) : Math.max(9, Math.round(4.2 * Math.sqrt(stocks))))

/** Where a dot is at time `t`, counted in frames. Null when either week around it has no rank. */
export function between(points: (Point | null)[], t: number): Point | null {
  const i = Math.floor(t), from = points[i], to = points[Math.ceil(t)]
  return from && to ? { x: from.x + (to.x - from.x) * (t - i), y: from.y + (to.y - from.y) * (t - i) } : null
}

const PIECES = 8
/**
 * The way a dot came over the `weeks` up to `t`, cut into pieces from the oldest to the newest, so that each can be drawn
 * stronger than the one before. It turns at every week and ends at `head`, where the dot is drawn now.
 */
export function trail(points: (Point | null)[], t: number, weeks: number, head = between(points, t)): Point[][] {
  return Array.from({ length: PIECES }, (_, i) => {
    const from = t - weeks + (i * weeks) / PIECES, to = from + weeks / PIECES
    if (from < 0) return []
    const turns = points.slice(Math.floor(from) + 1, Math.ceil(to)), way = [between(points, from), ...turns, i === PIECES - 1 ? head : between(points, to)]
    return way.every((p) => p != null) ? (way as Point[]) : []
  })
}
export const pathOf = (way: Point[]) => way.map((p, i) => `${i ? "L" : "M"}${p.x.toFixed(2)} ${p.y.toFixed(2)}`).join("")

export type Dot = Point & { name: string; text: string; d: number; weight: number } // d: px; weight: who is named first when room is short
export type Side = "right" | "left" | "top" | "bottom" | "top-right" | "bottom-right" | "top-left" | "bottom-left"
type Box = { x: number; l: number; r: number; t: number; b: number } // px; x: of the dot it belongs to

const LONGEST = 11, LINE = 14, GAP = 4
export const shortName = (name: string) => (name.length > LONGEST ? `${name.slice(0, LONGEST - 1).trimEnd()}…` : name)
const textWidth = (text: string) => [...text].reduce((w, c) => w + (c.charCodeAt(0) > 0x1100 ? 10 : 6.4), 2)
/** Side by side boxes must stand in the order of their dots: then a wider plot only moves them further apart. */
const clash = (a: Box, b: Box) => a.t < b.b && a.b > b.t && !(a.x <= b.x && a.r <= b.l) && !(a.x >= b.x && a.l >= b.r)

const steps = (a: Point, b: Point) => Array.from({ length: 9 }, (_, i) => between([a, b], i / 8)!) // a line as small boxes

/**
 * Greedy: the heaviest dot chooses first, and keeps off the trails if it can. A name that would cover a dot or another
 * name is left out: pointing at the dot, or choosing it, still says it. Placed for the narrowest plot of its kind, and
 * right in every wider one.
 */
export function placeLabels(dots: Dot[], { width, height, most = Infinity, ways = [] }: { width: number; height: number; most?: number; ways?: Point[][] }): Map<string, Side> {
  const box = (p: Point, r: number): Box => ({ x: p.x, l: (p.x * width) / 100 - r, r: (p.x * width) / 100 + r, t: (p.y * height) / 100 - r, b: (p.y * height) / 100 + r })
  const marks = dots.map((dot) => ({ name: dot.name, ...box(dot, dot.d / 2) })), taken: Box[] = [], out = new Map<string, Side>()
  const lines = ways.flatMap((way) => way.flatMap((p, i) => (i ? steps(way[i - 1]!, p).map((q) => box(q, 2)) : [])))
  for (const dot of [...dots].sort((a, b) => b.weight - a.weight)) {
    if (out.size >= most) break
    const m = marks.find((mark) => mark.name === dot.name)!, w = textWidth(dot.text), cx = (m.l + m.r) / 2, cy = (m.t + m.b) / 2
    const { x } = dot, slant = ((m.r - m.l) / 2) * 0.71 + 2 // from the middle to a corner of the disc
    const at = (l: number, t: number): Box => ({ x, l, r: l + w, t, b: t + LINE })
    const spots: [Side, Box][] = [
      ["right", at(m.r + GAP, cy - LINE / 2)], ["left", at(m.l - GAP - w, cy - LINE / 2)],
      ["top", at(cx - w / 2, m.t - GAP - LINE)], ["bottom", at(cx - w / 2, m.b + GAP)],
      ["top-right", at(cx + slant, cy - slant - LINE)], ["bottom-right", at(cx + slant, cy + slant)],
      ["top-left", at(cx - slant - w, cy - slant - LINE)], ["bottom-left", at(cx - slant - w, cy + slant)],
    ]
    const free = spots.filter(([, b]) => b.l >= 0 && b.r <= width && b.t >= 0 && b.b <= height
      && !taken.some((t) => clash(b, t)) && !marks.some((mark) => mark.name !== dot.name && clash(b, mark)))
    const spot = free.find(([, b]) => !lines.some((line) => clash(b, line))) ?? free[0]
    if (!spot) continue
    taken.push(spot[1])
    out.set(dot.name, spot[0])
  }
  return out
}
