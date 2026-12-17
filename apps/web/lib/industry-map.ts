import type { Industry } from "@/lib/schemas"

/** Where each industry sits on the map, in % of the plot, and which labels fit at a given plot size. */
export type Spot = { item: Industry; x: number; y: number; d: number; pad: number; change: number } // d: bubble px, pad: px kept free around it
export type Label = { name: string; text: string; side: "right" | "left" | "top" | "bottom" }

const PAD = 4 // % kept free at the left and right edges
const MAX_LABEL = 11

export const xOf = (rs: number) => PAD + ((100 - 2 * PAD) * rs) / 100
const monthChange = (i: Industry) => i.rs - i.rs_month_ago

/** Symmetric, so the zero line stays in the middle, with room above and below for the corner captions. */
export function changeLimit(items: Industry[]): number {
  return Math.max(20, Math.ceil((Math.max(...items.map((i) => Math.abs(monthChange(i)))) * 1.3) / 10) * 10)
}

export function spots(items: Industry[], limit: number, held: Set<string>): Spot[] {
  return items.map((item) => ({
    item,
    x: xOf(item.rs),
    y: 50 - (50 * monthChange(item)) / limit,
    d: Math.round(8 + 3.2 * Math.sqrt(item.stocks)),
    pad: held.has(item.name) ? 4 : 0, // the ring around an industry the model book owns
    change: monthChange(item),
  }))
}

const textWidth = (text: string) => [...text].reduce((w, c) => w + (c.charCodeAt(0) > 0x1100 ? 11.5 : 6.5), 4)
type Box = { l: number; r: number; t: number; b: number }
const hits = (a: Box, b: Box) => a.l < b.r && a.r > b.l && a.t < b.b && a.b > b.t

/**
 * Greedy: names in `first`, then the industries farthest from the centre, get their label first. A label that
 * would cover a bubble, another label or a corner caption is left out; hovering or selecting still names it.
 */
export function placeLabels(all: Spot[], first: Set<string>, width: number, height: number, scale = 1): Label[] {
  const bubbles = new Map(all.map((s): [string, Box] => {
    const cx = (s.x * width) / 100, cy = (s.y * height) / 100, r = (s.d * scale) / 2 + s.pad
    return [s.item.name, { l: cx - r, r: cx + r, t: cy - r, b: cy + r }]
  }))
  const taken: Box[] = [0, 1].flatMap((x) => [0, 1].map((y) => ({
    l: x ? width - 130 : 0, r: x ? width : 130, t: y ? height - 42 : 0, b: y ? height : 42,
  })))
  const rank = (s: Spot) => (first.has(s.item.name) ? 1000 : 0) + Math.abs(s.item.rs - 50) + 1.5 * Math.abs(s.change) + (s.item.stage === "주도" ? 15 : 0)
  const out: Label[] = []
  for (const s of [...all].sort((a, b) => rank(b) - rank(a))) {
    const name = s.item.name
    const text = name.length > MAX_LABEL ? `${name.slice(0, MAX_LABEL - 1).trimEnd()}…` : name
    const b = bubbles.get(name)!, w = textWidth(text), h = 15, cx = (b.l + b.r) / 2, cy = (b.t + b.b) / 2
    const options: [Label["side"], Box][] = [
      ["right", { l: b.r + 3, r: b.r + 3 + w, t: cy - h / 2, b: cy + h / 2 }],
      ["left", { l: b.l - 3 - w, r: b.l - 3, t: cy - h / 2, b: cy + h / 2 }],
      ["top", { l: cx - w / 2, r: cx + w / 2, t: b.t - 3 - h, b: b.t - 3 }],
      ["bottom", { l: cx - w / 2, r: cx + w / 2, t: b.b + 3, b: b.b + 3 + h }],
    ]
    const fit = options.find(([, o]) => o.l >= 0 && o.r <= width && o.t >= 0 && o.b <= height
      && !taken.some((t) => hits(o, t)) && ![...bubbles].some(([other, t]) => other !== name && hits(o, t)))
    if (!fit) continue
    taken.push(fit[1])
    out.push({ name, text, side: fit[0] })
  }
  return out
}
