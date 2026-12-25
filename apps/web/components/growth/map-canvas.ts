import { ink } from "@/components/charts/ink"
import type { Place } from "@/lib/closeness"
import { createSprings } from "@/lib/springs"

import { createField } from "./map-field"
import { PLAIN, strength } from "./shades"

/** Everything about the map that stays: one unit is one condition, the middle is 0, 0. */
export type MapData = { places: Place[]; far: number[][]; radius: number[]; tree: { parent: number | null; depth: number }[] }
/** The name of a part of the map: the condition its nodes share, and how they did. */
export type Sign = { key: string; over: string; title: string; value: number; members: number[] }
/** A node with a ring of its own colour and a name that stays beside it. A quiet one gives way where there is no room, and says no number. */
export type Mark = { node: number; name: string; color: string; quiet: boolean }
export type MapLook = {
  /** Difference to the KOSPI over the time chosen, in %p, and how large one has the full colour. */
  values: number[]
  full: number
  /** Which nodes have the condition chosen. */
  lit: boolean[]
  /** Tapped, walked to or under the pointer elsewhere: it and its relatives stand out from the rest. */
  focus: number | null
  picked: number
  /** What the one that stands out is compared with. */
  base: number
  signs: Sign[]
  marks: Mark[]
  /** Nodes one after the other, joined by a line in the colour of the last one's mark. */
  trail: number[]
}
export type MapWords = {
  value: (value: number) => string
  /** What a step along a link changes, and the condition a link stands for. */
  change: (from: number, to: number) => string
  link: (a: number, b: number) => string
  apart: (conditions: number) => string
}
export type MapEvents = { over: (node: number | null) => void; pick: (node: number | null) => void; sign: (key: string) => void; view: (zoom: number, whole: boolean) => void; wheel: () => void }

const STEPS = 40 // shades from the index to the full colour
export const CLOSEST = 6
const GENERATION = 36, SPROUT = 720 // ms from one generation to the next, and for one to find its place
/** Where a name begins (1), ends (-1) or has its middle (0), whether it is above or below its node, and how many px further out than right beside it. */
const SIDES = [0, 16, 32, 48].flatMap((out) => [[0, -1], [0, 1], [1, 0], [-1, 0], [1, -1], [-1, -1], [1, 1], [-1, 1]].map(([align, level]) => ({ align: align!, level: level!, out })))
const RIM = 3 // px, from a node to its ring
const LEAST = 3 // px, the radius of the smallest node
const HOLD = 220 // ms a finger rests on a node to pick it up; sooner, a movement up or down scrolls the page

type Rgb = [number, number, number]
type Box = { left: number; right: number; top: number; bottom: number }
type Piece = { text: string; color?: string; bold?: boolean }
type Point = { x: number; y: number }
type Spot = Point & { r: number }

const clamp = (v: number, low: number, high: number) => Math.min(high, Math.max(low, v))
const smooth = (v: number, low: number, high: number) => { const t = clamp((v - low) / (high - low), 0, 1); return t * t * (3 - 2 * t) }
const rgbOf = (token: string) => ink(token).match(/[\d.]+/g)!.slice(0, 3).map(Number) as Rgb
const blend = (a: Rgb, b: Rgb, t: number) => a.map((v, i) => Math.round(v + (b[i]! - v) * t)) as Rgb
const overlap = (a: Box, b: Box) => a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom
/** From the rim of a node to a box. */
const away = ({ x, y, r }: Spot, box: Box) => Math.hypot(clamp(x, box.left, box.right) - x, clamp(y, box.top, box.bottom) - y) - r
/** Whether the straight line from one node to a box runs over another. */
const crosses = (from: Spot, box: Box, { x, y, r }: Spot) => {
  const dx = clamp(from.x, box.left, box.right) - from.x, dy = clamp(from.y, box.top, box.bottom) - from.y, t = ((x - from.x) * dx + (y - from.y) * dy) / (dx * dx + dy * dy || 1)
  return t > 0 && t < 1 && Math.hypot(from.x + t * dx - x, from.y + t * dy - y) < r
}
const covers = (box: Box, { x, y, r }: Spot) => x + r + 2 > box.left && x - r - 2 < box.right && y + r + 2 > box.top && y - r - 2 < box.bottom

function readInks() {
  const card = rgbOf("--card"), plain = blend(card, rgbOf("--muted-foreground"), PLAIN), up = rgbOf("--up"), down = rgbOf("--down")
  const fills = Array.from({ length: 2 * STEPS + 1 }, (_, i) => { const v = (i - STEPS) / STEPS; return `rgb(${blend(plain, v > 0 ? up : down, strength(v, 1)).join()})` })
  return { fills, ways: { up, down }, card: ink("--card"), text: ink("--foreground"), muted: ink("--muted-foreground"), up: ink("--up"), down: ink("--down"), dark: card[0] + card[1] + card[2] < 380 }
}
/** The place of a value among the shades; `v` is its share of the full colour, below 0 for behind. */
const shadeOf = (v: number) => Math.round(clamp(v, -1, 1) * STEPS) + STEPS

/**
 * The map on its canvas: a field of colour for how a neighbourhood did, links where one condition differs, and nodes that
 * can be pulled about. It draws only while something moves.
 */
export function createMap(canvas: HTMLCanvasElement, { places, far, radius, tree }: MapData, words: MapWords, on: MapEvents) {
  const context = canvas.getContext("2d")!, n = places.length, still = matchMedia("(prefers-reduced-motion: reduce)")
  const near = far.map((row) => row.flatMap((d, i) => (d === 1 ? [i] : [])))
  const links = near.flatMap((list, a) => list.flatMap((b) => (b < a ? [{ a, b, main: tree[a]!.parent === b || tree[b]!.parent === a }] : [])))
  const eldest = tree.map((_, i) => i).sort((a, b) => tree[a]!.depth - tree[b]!.depth)
  const font = getComputedStyle(document.body).fontFamily

  let inks = readInks(), look: MapLook | null = null, hover: number | null = null, focus: number | null = null, hint: Set<number> | null = null
  let width = 0, height = 0, ratio = 1, unit = 0, upright: boolean | null = null
  let home = places, springs = createSprings(home, far, radius), half = { x: 1, y: 1 }, field: ReturnType<typeof createField> | null = null
  let zoom = 1, shift: Point = { x: 0, y: 0 }, named = 1
  let spots: (Point & { sign: Sign })[] = [], signBoxes: (Box & { key: string })[] = []

  const shown = new Float64Array(n), share = new Float64Array(n), light = new Float64Array(n).fill(1), soil = new Float64Array(n).fill(1), size = new Float64Array(n).fill(1)
  const sides = new Map<number, number>(), waiting = new Set<number>() // where each name stands beside its node, and the landmarks whose name has no room yet
  let frame = 0, before = 0, opening: number | null = null, pulling = false, stale = true, calm = 1 // 0 while one stands out from the rest
  let turning: { from: Float64Array; share: Float64Array; start: number } | null = null
  let gliding: { zoom: number; shift: Point; toZoom: number; to: Point; start: number } | null = null

  // ---- where things are
  const px = (i: number) => width / 2 + shift.x + springs.x[i]! * unit * zoom
  const py = (i: number) => height / 2 + shift.y + springs.y[i]! * unit * zoom
  const dot = (i: number) => Math.max(LEAST, radius[i]! * unit) * zoom ** 0.5 * size[i]!

  function measure() {
    const box = canvas.getBoundingClientRect()
    if (!box.width || !box.height) return
    width = box.width; height = box.height; ratio = Math.min(3, devicePixelRatio || 1)
    canvas.width = Math.round(width * ratio); canvas.height = Math.round(height * ratio)
    // On a narrow screen the map stands on end; what lay to the right is then at the top. Distances stay what they are.
    if (upright !== height > width) {
      upright = height > width
      home = upright ? places.map(([x, y]): Place => [y, -x]) : places
      springs = createSprings(home, far, radius)
      half = { x: Math.max(...home.map((p) => Math.abs(p[0]))), y: Math.max(...home.map((p) => Math.abs(p[1]))) }
      field = createField(home, half)
      pulling = false; stale = true
    }
    const edge = width < 480 ? 18 : 32 // room for a name below the lowest node
    unit = Math.min((width - 2 * edge) / (2 * half.x), (height - 2 * edge) / (2 * half.y))
    for (let k = 0; k < 12 && atRest().some((spot) => corners().some((corner) => covers(corner, spot))); k++) unit *= 0.97 // none starts under a corner
    settleShift()
    nameParts()
  }

  // ---- words
  const setFont = (bold: boolean | undefined, points: number) => { context.font = `${bold ? 600 : 400} ${points}px ${font}` }
  const widthOf = (pieces: Piece[], points: number) => pieces.reduce((sum, p) => { setFont(p.bold, points); return sum + context.measureText(p.text).width }, 0)
  const boxOf = (wide: number, x: number, y: number, side: number, points: number): Box => {
    const left = clamp(side < 0 ? x - wide : side > 0 ? x : x - wide / 2, 4, Math.max(4, width - wide - 4))
    return { left, right: left + wide, top: y - points * 0.85, bottom: y + points * 0.3 }
  }
  /** Words in a row, ringed with the background so that lines do not cross them. `side`: -1 ends at x, 1 begins there, 0 is centred. */
  function write(pieces: Piece[], x: number, y: number, side: number, points: number, alpha: number): Box {
    const box = boxOf(widthOf(pieces, points), x, y, side, points)
    context.globalAlpha = alpha; context.lineJoin = "round"; context.lineWidth = 3.5; context.strokeStyle = inks.card
    for (const ring of [true, false]) {
      let at = box.left
      for (const p of pieces) {
        setFont(p.bold, points)
        if (ring) context.strokeText(p.text, at, y)
        else { context.fillStyle = p.color ?? inks.text; context.fillText(p.text, at, y) }
        at += context.measureText(p.text).width
      }
    }
    context.globalAlpha = 1
    return box
  }
  const SAMPLE = words.value(-10) // names keep their places when only the numbers change
  /** A result in the colour of the sign it is written with; what is rounded to zero has neither. */
  const result = (v: number, bold = true): Piece => { const text = words.value(v); return { text, color: text[0] === "+" ? inks.up : text[0] === "-" ? inks.down : undefined, bold } }
  const points = () => (width < 480 ? 11 : 12)

  const spotOf = (i: number): Spot => ({ x: px(i), y: py(i), r: dot(i) })
  /** Every node in its own place on the whole map. */
  const atRest = () => home.map(([x, y], i): Spot => ({ x: width / 2 + x * unit, y: height / 2 + y * unit, r: Math.max(LEAST, radius[i]! * unit) }))
  /** Above a node, below it, right or left of it, then above and below again towards one side; and the same again further out. */
  function beside({ x, y, r }: Spot, wide: number, side: number): { x: number; y: number; align: number; box: Box } {
    const p = points(), { align, level, out } = SIDES[side]!, gap = r + 8 + out, tx = x + align * (level ? out : gap), ty = level < 0 ? y - gap : level > 0 ? y + gap + 0.75 * p : y + 0.35 * p
    return { x: tx, y: ty, align, box: boxOf(wide, tx, ty, align, p) }
  }
  /**
   * The side where a name covers the fewest nodes, its own among them once it is pushed back from the edge, and is not taken
   * for the name of one of its `rivals`; and how often it does. Further out only if `loose`, and rather not across a node.
   */
  function sideOf(own: Spot, wide: number, others: Spot[], taken: Box[], { at = 0, rivals = [], loose = false }: { at?: number; rivals?: Spot[]; loose?: boolean } = {}) {
    const wrong = (side: number) => {
      const { y, box } = beside(own, wide, side), mine = away(own, box)
      return others.filter((o) => covers(box, o)).length + taken.filter((t) => overlap(t, box)).length + rivals.filter((o) => away(o, box) < mine + 5).length + (y < 14 || y > height - 4 ? 9 : 0)
    }
    const cost = (side: number) => { const { out } = SIDES[side]!; return wrong(side) + (out ? out / 100 + 0.3 * others.filter((o) => crosses(own, beside(own, wide, side).box, o)).length : 0) }
    const side = SIDES.flatMap((s, i) => (loose || !s.out ? [i] : [])).reduce((best, side) => (cost(side) < cost(best) ? side : best), at)
    return { side, covered: wrong(side) }
  }
  /** The corners belong to the two scales and the buttons. */
  const corners = (): Box[] => [{ left: 0, right: 220, top: 0, bottom: 34 }, { left: 0, right: 140, top: height - 36, bottom: height }, { left: width - 106, right: width, top: height - 46, bottom: height }]
  const wordsOf = (mark: Mark): Piece[] => (mark.quiet ? [{ text: mark.name, color: ink(mark.color), bold: true }] : [{ text: `${mark.name} `, bold: true }, result(shown[mark.node]!)])
  /** A ring takes room too. */
  const ringed = (spots: Spot[]) => spots.map((spot, i) => (look!.marks.some((m) => m.node === i) ? { ...spot, r: spot.r + RIM } : spot))
  /** Puts the marked nodes' names where they cover the least, and says where that is. A quiet one waits until it covers none. `anew`: on the whole map, where a name stands must not depend on where it stood before. */
  function nameMarks(at: Spot[], anew: boolean) {
    waiting.clear()
    const taken = corners(), others = ringed(at)
    for (const mark of [...look!.marks].sort((a, b) => Number(a.quiet) - Number(b.quiet))) {
      const i = mark.node, wide = widthOf([{ text: mark.quiet ? mark.name : `${mark.name} ${SAMPLE}`, bold: true }], points()), rivals = look!.marks.flatMap((m) => (m.node === i ? [] : [at[m.node]!]))
      const { side, covered } = sideOf(at[i]!, wide, others, taken, { at: anew ? 0 : sides.get(i), rivals, loose: mark.quiet })
      sides.set(i, side)
      if (covered && mark.quiet) waiting.add(i)
      else taken.push(beside(at[i]!, wide, side).box)
    }
    return taken
  }
  /** The names that stay: beside the landmarks, and for each part among its own nodes and not far from its middle, where it covers none. A part without such a place goes unnamed. */
  function nameParts() {
    spots = []
    if (!look || !unit) return
    const rest = ringed(atRest()), taken = nameMarks(atRest(), true)
    for (const sign of look.signs) {
      if (spots.length === (width < 480 ? 3 : 6)) break
      const over = widthOf([{ text: sign.over }], points() - 1), title = widthOf([{ text: `${sign.title} ${SAMPLE}`, bold: true }], points() + 1), wide = Math.max(over, title), high = 2.7 * points()
      const own = new Set(sign.members), mx = sign.members.reduce((s, i) => s + rest[i]!.x, 0) / own.size, my = sign.members.reduce((s, i) => s + rest[i]!.y, 0) / own.size
      const step = 0.15 * unit, around = (1.5 * unit) ** 2
      let best = { cost: Infinity, x: 0, y: 0, box: taken[0]! }
      for (let x = wide / 2 + 6; x < width - wide / 2 - 6; x += step) for (let y = high / 2 + 6; y < height - high / 2 - 6; y += step) {
        const away = Math.hypot(x - mx, y - my) / unit, box = { left: x - wide / 2, right: x + wide / 2, top: y - high / 2, bottom: y + high / 2 }
        if (away > 5 || 0.3 * away >= best.cost || taken.some((t) => overlap(box, t))) continue
        const upper = { ...box, left: x - over / 2, right: x + over / 2, bottom: y }, lower = { ...box, left: x - title / 2, right: x + title / 2, top: y }
        if (rest.some((o) => covers(upper, o) || covers(lower, o))) continue
        let mine = 0, all = 0.5
        rest.forEach((o, i) => { if ((o.x - x) ** 2 + (o.y - y) ** 2 < around) { all++; if (own.has(i)) mine++ } })
        if (mine < 0.6 * all) continue
        const cost = 0.3 * away + 5 * (1 - mine / all)
        if (cost < best.cost) best = { cost, x, y, box }
      }
      if (best.cost < Infinity) { taken.push(best.box); spots.push({ x: (best.x - width / 2) / unit, y: (best.y - height / 2) / unit, sign }) }
    }
  }

  // ---- the picture
  function draw() {
    if (!look || !field) return
    if (stale) { field.paint(springs.x, springs.y, share, (i) => soil[i]! * size[i]!, inks.ways); stale = false }
    const c = context, scale = unit * zoom, active = focus ?? look.picked, close = focus === null ? [] : near[focus]!
    c.setTransform(ratio, 0, 0, ratio, 0, 0)
    c.clearRect(0, 0, width, height)
    c.imageSmoothingEnabled = true; c.imageSmoothingQuality = "high"
    c.globalAlpha = (inks.dark ? 0.42 : 0.3) * (0.45 + 0.55 * calm)
    c.drawImage(field.canvas, width / 2 + shift.x + field.left * scale, height / 2 + shift.y + field.top * scale, field.width * scale, field.height * scale)

    for (const { a, b, main } of links) {
      const own = a === active || b === active, alpha = Math.min(light[a]!, light[b]!) * Math.min(size[a]!, size[b]!) * (own ? 0.8 : main ? 0.3 : 0.15)
      c.globalAlpha = alpha; c.strokeStyle = own ? inks.text : inks.muted; c.lineWidth = own ? 1.5 : main ? 1.2 : 1
      c.beginPath(); c.moveTo(px(a), py(a)); c.lineTo(px(b), py(b)); c.stroke()
    }
    follow()
    const apart = focus === null ? 0 : far[focus]![look.base]!
    if (apart > 1) {
      c.globalAlpha = 0.6; c.strokeStyle = inks.text; c.lineWidth = 1.25; c.setLineDash([3, 4])
      c.beginPath(); c.moveTo(px(active), py(active)); c.lineTo(px(look.base), py(look.base)); c.stroke(); c.setLineDash([])
    }

    const rings = new Map(look.marks.map((m) => [m.node, ink(m.color)]))
    for (let i = 0; i < n; i++) {
      const x = px(i), y = py(i), r = dot(i), ring = rings.get(i), own = i === look.picked || i === focus || (i === look.base && focus !== null)
      if (r < 0.2 || x < -20 || y < -20 || x > width + 20 || y > height + 20) continue
      c.globalAlpha = ring || own ? 1 : light[i]!; c.fillStyle = inks.card; c.beginPath(); c.arc(x, y, r + (ring || own ? 2.5 : 1.25), 0, 7); c.fill()
      c.globalAlpha = Math.max(light[i]!, ring || own ? 0.35 : 0); c.fillStyle = inks.fills[shadeOf(share[i]!)]!; c.beginPath(); c.arc(x, y, r, 0, 7); c.fill()
      if (!ring && !own) continue
      c.globalAlpha = own ? 1 : Math.max(0.45, light[i]!); c.strokeStyle = own ? inks.text : ring!; c.lineWidth = i === active ? 2.25 : 1.75
      c.beginPath(); c.arc(x, y, r + (grip?.kind === "node" && grip.ready && i === focus ? 5 : RIM), 0, 7); c.stroke()
    }
    if (named !== zoom && !pulling && opening === null) { named = zoom; nameMarks(places.map((_, i) => spotOf(i)), zoom === 1) }
    label(close, active, apart)
    c.globalAlpha = 1
  }

  /** The way from one node of the trail to the next, the older the fainter, each step bent a little so that two along the same way can be told apart. */
  function follow() {
    const way = look!.trail, last = way.length - 1, mark = look!.marks.find((m) => m.node === way[last])
    if (last < 1 || !mark || opening !== null) return
    context.strokeStyle = ink(mark.color); context.lineWidth = 1.75; context.lineCap = "round"
    for (let k = 1; k <= last; k++) {
      const a = way[k - 1]!, b = way[k]!
      if (a === b) continue
      const x = px(b) - px(a), y = py(b) - py(a)
      context.globalAlpha = (0.12 + 0.73 * (k / last) ** 2) * (0.3 + 0.7 * calm)
      context.beginPath(); context.moveTo(px(a), py(a)); context.quadraticCurveTo(px(a) + x / 2 - 0.12 * y, py(a) + y / 2 + 0.12 * x, px(b), py(b)); context.stroke()
    }
  }

  function label(close: number[], active: number, apart: number) {
    const p = points(), grown = opening === null ? 1 : 0, free = (box: Box) => taken.every((t) => !overlap(box, t))
    const numbers = focus === null ? smooth(zoom, 1.7, 2.3) : 0, names = focus === null ? smooth(zoom, 2.6, 3.4) : 0
    const nodes = focus !== null ? [active, look!.base, ...close] : numbers > 0.02 ? places.map((_, i) => i) : []
    const taken: Box[] = [...corners(), ...nodes.map((i) => ({ left: px(i) - dot(i), right: px(i) + dot(i), top: py(i) - dot(i), bottom: py(i) + dot(i) }))]
    const put = (pieces: Piece[], x: number, y: number, side: number, size: number, alpha: number) => taken.push(write(pieces, x, y, side, size, alpha * grown))
    /** A thin line from a node to its name, where that stands further off. */
    const lead = (i: number, x: number, y: number, rim: number, color: string, alpha: number) => {
      const dx = x - px(i), dy = y - py(i), edge = (dot(i) + rim) / (Math.hypot(dx, dy) || 1)
      context.globalAlpha = 0.6 * alpha * grown; context.strokeStyle = color; context.lineWidth = 1
      context.beginPath(); context.moveTo(px(i) + dx * edge, py(i) + dy * edge); context.lineTo(x, y); context.stroke()
    }
    const name = (i: number, pieces: Piece[], side: number, alpha = 1) => {
      const { x, y, align, box } = beside(spotOf(i), widthOf(pieces, p), side)
      if (SIDES[side]!.out) lead(i, clamp(px(i), box.left, box.right), clamp(py(i), box.top, box.bottom), RIM + 1, pieces[0]!.color ?? inks.muted, alpha)
      put(pieces, x, y, align, p, alpha)
    }

    const marked = new Map(look!.marks.map((m) => [m.node, m]))
    const titled = (i: number): Piece[] => { const mark = marked.get(i); return mark && !mark.quiet ? wordsOf(mark) : [result(shown[i]!)] }
    if (focus !== null) name(active, titled(active), sides.get(-1) ?? 0)
    for (const mark of look!.marks) if (calm > 0.05 && mark.node !== focus && !close.includes(mark.node) && !waiting.has(mark.node)) name(mark.node, wordsOf(mark), sides.get(mark.node) ?? 0, calm * Math.max(0.3, light[mark.node]!))
    // What each relative changes stands beside it, on the outer side if there is room; the panel lists them all.
    for (const i of [...close].sort((a, b) => py(a) - py(b))) {
      const said = width < 480 ? words.link(active, i) : words.change(active, i), pieces = [{ text: `${said} ` }, result(shown[i]!)], wide = widthOf(pieces, p)
      const out = px(i) >= px(active) ? 1 : -1, gap = dot(i) + 7
      const place = [out, -out].flatMap((side) => [0.35, 1.5, -0.8, 2.6, -1.9].map((down) => ({ side, moved: Math.abs(down) > 1.5, x: px(i) + side * gap, y: py(i) + down * p })))
        .find(({ side, x, y }) => (side > 0 ? x + wide < width - 4 : x - wide > 4) && free(boxOf(wide, x, y, side, p)))
      if (!place) continue
      if (place.moved) lead(i, place.x, place.y - 0.35 * p, 2, inks.muted, 1)
      put(pieces, place.x, place.y, place.side, p, 1)
    }
    if (apart > 1) {
      const pieces = [{ text: words.apart(apart), bold: true }], wide = widthOf(pieces, p), on = (t: number) => [px(active) + (px(look!.base) - px(active)) * t, py(active) + (py(look!.base) - py(active)) * t + 4] as const
      const t = [0.5, 0.6, 0.4, 0.7, 0.3, 0.8].find((t) => free(boxOf(wide, ...on(t), 0, p)))
      if (t !== undefined) put(pieces, ...on(t), 0, p, 1)
    }

    signBoxes = []
    const parts = (1 - smooth(zoom, 1.9, 2.9)) * calm * grown
    if (parts > 0.02) for (const { x, y, sign } of spots) {
      const cx = width / 2 + shift.x + x * unit * zoom, cy = height / 2 + shift.y + y * unit * zoom, own = !hint || sign.members.every((i) => hint!.has(i)), alpha = parts * (own ? 1 : 0.2)
      const over: Piece[] = [{ text: sign.over, color: inks.muted }], title = [{ text: `${sign.title} `, bold: true }, result(sign.value)]
      const a = boxOf(widthOf(over, p - 1), cx, cy - 0.35 * p, 0, p - 1), b = boxOf(widthOf(title, p + 1), cx, cy + 0.95 * p, 0, p + 1)
      const box = { left: Math.min(a.left, b.left) - 4, right: Math.max(a.right, b.right) + 4, top: a.top - 4, bottom: b.bottom + 4 }
      if (focus !== null && !free(box)) continue
      write(over, cx, cy - 0.35 * p, 0, p - 1, alpha); write(title, cx, cy + 0.95 * p, 0, p + 1, alpha)
      taken.push(box); signBoxes.push({ ...box, key: sign.key })
    }
    // Closer in, every node says how it did, and every link what it stands for.
    if (numbers > 0.02) for (let i = 0; i < n; i++) {
      if (marked.has(i)) continue
      const pieces = [result(shown[i]!, false)], y = py(i) + dot(i) + p + 3, box = boxOf(widthOf(pieces, p - 1), px(i), y, 0, p - 1)
      if (light[i]! > 0.5 && px(i) > 0 && px(i) < width && y > 0 && y < height && free(box)) put(pieces, px(i), y, 0, p - 1, numbers * light[i]!)
    }
    if (names > 0.02) for (const { a, b } of links) {
      const x = (px(a) + px(b)) / 2, y = (py(a) + py(b)) / 2 + 3, pieces = [{ text: words.link(a, b), color: inks.muted }]
      if (Math.min(light[a]!, light[b]!) > 0.5 && x > 0 && x < width && y > 0 && y < height && free(boxOf(widthOf(pieces, p - 1), x, y, 0, p - 1))) put(pieces, x, y, 0, p - 1, names)
    }

    // The scale, as on any map.
    const step = unit * zoom, count = Math.max(1, Math.floor(110 / step)), long = count * step, base = height - 14, scale: Piece[] = [{ text: words.apart(count), color: inks.muted }]
    context.globalAlpha = 0.8; context.fillStyle = inks.card; context.beginPath(); context.roundRect(8, base - 8 - p, Math.max(long, widthOf(scale, p - 1)) + 12, p + 14, 6); context.fill()
    context.globalAlpha = 0.9; context.strokeStyle = inks.muted; context.lineWidth = 1
    context.beginPath(); context.moveTo(14, base - 4); context.lineTo(14, base); context.lineTo(14 + long, base); context.lineTo(14 + long, base - 4); context.stroke()
    write(scale, 14, base - 8, 1, p - 1, 1)
  }

  // ---- time
  const wake = () => { if (!frame) frame = requestAnimationFrame(tick) }
  function tick(now: number) {
    frame = 0
    const passed = before ? Math.min(50, now - before) : 1000 / 60
    before = now
    const busy = [grow(now), pull(passed), fade(now, passed), glide(now)].includes(true)
    draw()
    if (busy) wake()
    else before = 0
  }

  /** The map grows from its root: each node leaves its parent's place for its own and swings past it once. */
  function grow(now: number) {
    if (opening === null) return false
    if (!opening) opening = now
    let growing = false
    for (const i of eldest) {
      const { parent, depth } = tree[i]!, t = clamp((now - opening - depth * GENERATION) / SPROUT, 0, 1), way = t < 1 ? 1 - Math.exp(-5.5 * t) * Math.cos(7 * t) : 1
      size[i] = Math.min(1, 3 * t); growing ||= t < 1
      springs.x[i] = parent === null ? home[i]![0] : springs.x[parent]! + (home[i]![0] - home[parent]![0]) * way
      springs.y[i] = parent === null ? home[i]![1] : springs.y[parent]! + (home[i]![1] - home[parent]![1]) * way
    }
    if (!growing) { opening = null; pulling = true }
    stale = true
    return true
  }
  function pull(passed: number) {
    if (!pulling || opening !== null) return false
    const held = grip?.kind === "node" && grip.moved ? grip.node : null
    if (still.matches) { springs.settle(held); pulling = false } else pulling = springs.run(passed, held)
    stale = true
    return pulling
  }
  function fade(now: number, passed: number) {
    if (!look) return false
    const family = focus === null ? null : new Set([focus, look.base, ...near[focus]!]), way = still.matches ? 1 : 1 - Math.exp(-passed / 70)
    let busy = Math.abs(calm - (family ? 0 : 1)) > 0.01
    calm = busy ? calm + ((family ? 0 : 1) - calm) * way : family ? 0 : 1
    for (let i = 0; i < n; i++) {
      const own = look.lit[i]! && (!hint || hint.has(i)), bright = (family ? family.has(i) : own) ? 1 : 0.13, full = own ? 1 : 0
      if (Math.abs(soil[i]! - full) > 0.01) { soil[i]! += (full - soil[i]!) * way; stale = busy = true } else if (soil[i] !== full) { soil[i] = full; stale = true }
      if (Math.abs(light[i]! - bright) > 0.01) { light[i]! += (bright - light[i]!) * way; busy = true } else light[i] = bright
    }
    if (turning) {
      const t = still.matches ? 1 : clamp((now - turning.start) / 520, 0, 1), eased = t * t * (3 - 2 * t)
      for (let i = 0; i < n; i++) { shown[i] = turning.from[i]! + (look.values[i]! - turning.from[i]!) * eased; share[i] = turning.share[i]! + (look.values[i]! / look.full - turning.share[i]!) * eased }
      stale = true
      if (t < 1) busy = true
      else turning = null
    }
    return busy
  }
  function glide(now: number) {
    if (!gliding) return false
    const t = still.matches ? 1 : clamp((now - gliding.start) / 260, 0, 1), eased = 1 - (1 - t) ** 3
    zoom = gliding.zoom * (gliding.toZoom / gliding.zoom) ** eased
    shift = { x: gliding.shift.x + (gliding.to.x - gliding.shift.x) * eased, y: gliding.shift.y + (gliding.to.y - gliding.shift.y) * eased }
    if (t === 1) { zoom = gliding.toZoom; shift = gliding.to; gliding = null; tellView() }
    return t < 1
  }

  // ---- moving about
  const kept = (to: Point, at: number): Point => ({ x: clamp(to.x, -half.x * unit * at, half.x * unit * at), y: clamp(to.y, -half.y * unit * at, half.y * unit * at) })
  function settleShift() { shift = kept(shift, zoom) }
  const tellView = () => on.view(Math.round(zoom * 10) / 10, zoom < 1.01 && Math.hypot(shift.x, shift.y) < 1)
  /** The place under `at` stays where it is while the rest grows around it. */
  function around(at: Point, by: number): { zoom: number; shift: Point } {
    const next = clamp((gliding?.toZoom ?? zoom) * by, 1, CLOSEST), grown = next / zoom, x = at.x - width / 2, y = at.y - height / 2
    return { zoom: next, shift: next === 1 && by < 1 ? { x: 0, y: 0 } : kept({ x: x - (x - shift.x) * grown, y: y - (y - shift.y) * grown }, next) }
  }
  function glideTo(to: { zoom: number; shift: Point }) { gliding = { zoom, shift, toZoom: to.zoom, to: to.shift, start: performance.now() }; wake() }

  /** Moves the map just far enough for a node to be seen. */
  function reveal(node: number) {
    const x = px(node), y = py(node), room = 20, to = kept({ x: shift.x + clamp(x, room, width - room) - x, y: shift.y + clamp(y, room, height - room) - y }, zoom)
    if (Math.hypot(to.x - shift.x, to.y - shift.y) > 1) glideTo({ zoom, shift: to })
  }

  let grip: ({ x: number; y: number; moved: boolean } & ({ kind: "node"; node: number; dx: number; dy: number; ready: boolean } | { kind: "map"; shift: Point } | { kind: "two"; apart: number; zoom: number; shift: Point })) | null = null
  let resting: ReturnType<typeof setTimeout> | undefined
  const fingers = new Map<number, Point>()
  const pointOf = (e: { clientX: number; clientY: number }): Point => { const box = canvas.getBoundingClientRect(); return { x: e.clientX - box.left, y: e.clientY - box.top } }
  function nodeAt(at: Point, reach: number): number | null {
    let best: number | null = null, away = Infinity
    for (let i = 0; i < n; i++) { const d = Math.hypot(px(i) - at.x, py(i) - at.y) - dot(i); if (d < reach && d < away) { away = d; best = i } }
    return best
  }
  const signAt = (at: Point) => (focus === null && signBoxes.find((b) => at.x > b.left && at.x < b.right && at.y > b.top && at.y < b.bottom)?.key) || null
  function setHover(node: number | null) { if (node !== hover) { hover = node; refocus(); on.over(node); wake() } }
  const focusWords = (node: number): Piece[] => { const mark = look!.marks.find((m) => m.node === node); return [{ text: mark && !mark.quiet ? `${mark.name} ${SAMPLE}` : SAMPLE, bold: true }] }
  /** The one under the pointer, or else the one picked, stands out; its name goes where fewer of its relatives are. */
  function refocus() {
    focus = hover ?? look?.focus ?? null
    if (focus !== null && unit) sides.set(-1, sideOf(spotOf(focus), widthOf(focusWords(focus), points()), [focus, ...near[focus]!].map(spotOf), []).side)
  }
  function setHint(key: string | null) {
    const members = look?.signs.find((s) => s.key === key)?.members
    if (!!members !== !!hint || (members && !hint!.has(members[0]!))) { hint = members ? new Set(members) : null; wake() }
  }

  function down(e: PointerEvent) {
    if (e.pointerType === "mouse" && e.button) return
    const at = pointOf(e), touch = e.pointerType === "touch"
    fingers.set(e.pointerId, at)
    canvas.setPointerCapture(e.pointerId)
    gliding = null
    clearTimeout(resting)
    if (fingers.size === 2) {
      const [a, b] = [...fingers.values()] as [Point, Point]
      if (grip?.kind === "node" && grip.moved) { pulling = true; wake() }
      grip = { kind: "two", moved: true, x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, apart: Math.hypot(a.x - b.x, a.y - b.y) || 1, zoom, shift }
      return
    }
    if (fingers.size > 2) return
    const node = nodeAt(at, touch ? 16 : 8)
    grip = node === null ? { kind: "map", moved: false, ...at, shift } : { kind: "node", node, moved: false, ready: !touch, ...at, dx: px(node) - at.x, dy: py(node) - at.y }
    if (touch && node !== null) resting = setTimeout(() => { if (grip?.kind === "node") { grip.ready = true; setHover(node); wake() } }, HOLD)
  }
  function move(e: PointerEvent) {
    const at = pointOf(e)
    if (!grip) {
      if (e.pointerType === "touch") return
      const node = nodeAt(at, 8), sign = node === null ? signAt(at) : null
      canvas.style.cursor = node !== null || sign !== null ? "pointer" : "grab"
      setHover(node); setHint(sign)
      return
    }
    if (!fingers.has(e.pointerId)) return
    fingers.set(e.pointerId, at)
    if (grip.kind === "two") {
      const [a, b] = [...fingers.values()] as [Point, Point | undefined]
      if (!b) return
      const x = (a.x + b.x) / 2, y = (a.y + b.y) / 2, next = clamp((grip.zoom * Math.hypot(a.x - b.x, a.y - b.y)) / grip.apart, 1, CLOSEST), grown = next / grip.zoom
      zoom = next; shift = kept({ x: x - width / 2 - (grip.x - width / 2 - grip.shift.x) * grown, y: y - height / 2 - (grip.y - height / 2 - grip.shift.y) * grown }, next)
      tellView(); wake()
      return
    }
    if (!grip.moved) {
      const x = Math.abs(at.x - grip.x), y = Math.abs(at.y - grip.y), touch = e.pointerType === "touch"
      if (Math.hypot(x, y) < (touch ? 7 : 3)) return
      // Up or down is the page's, unless the finger has rested on a node.
      if (touch && y > x && !(grip.kind === "node" && grip.ready)) { grip = null; clearTimeout(resting); return }
      grip.moved = true
    }
    canvas.style.cursor = "grabbing"
    if (grip.kind === "map") { shift = kept({ x: grip.shift.x + at.x - grip.x, y: grip.shift.y + at.y - grip.y }, zoom); setHover(null); tellView(); wake(); return }
    if (opening !== null) { opening = null; size.fill(1) }
    grip.ready = true
    clearTimeout(resting)
    setHover(grip.node); setHint(null)
    springs.x[grip.node] = (at.x + grip.dx - width / 2 - shift.x) / (unit * zoom); springs.y[grip.node] = (at.y + grip.dy - height / 2 - shift.y) / (unit * zoom)
    pulling = true
    wake()
  }
  function up(e: PointerEvent) {
    const at = pointOf(e), done = grip
    fingers.delete(e.pointerId)
    clearTimeout(resting)
    if (done?.kind === "two") { if (!fingers.size) grip = null; return }
    grip = null
    if (!done) return
    canvas.style.cursor = "grab"
    if (done.moved) { if (done.kind === "node") pulling = true; wake(); if (e.pointerType !== "touch") move(e); return }
    if (e.type === "pointercancel") return
    const sign = done.kind === "map" ? signAt(at) : null
    if (sign) on.sign(sign)
    else { if (done.kind === "map") setHover(null); on.pick(done.kind === "node" ? done.node : null) }
  }
  const leave = () => { if (!grip) { setHover(null); setHint(null) } }
  const twice = (e: MouseEvent) => glideTo(around(pointOf(e), 1.8))
  function wheel(e: WheelEvent) {
    if (!e.ctrlKey && !e.metaKey) { if (document.activeElement === canvas) on.wheel(); return }
    e.preventDefault()
    const to = around(pointOf(e), Math.exp(-e.deltaY * (e.deltaMode ? 0.05 : Math.abs(e.deltaY) < 50 ? 0.01 : 0.0022)))
    gliding = null; zoom = to.zoom; shift = to.shift
    tellView(); wake()
  }
  // A finger that moves up or down scrolls the page, unless it holds a node or there are two of them.
  const ours = (e: TouchEvent) => { if ((e.touches.length > 1 || (grip?.kind === "node" && grip.ready)) && e.cancelable) e.preventDefault() }

  const listening = new AbortController(), { signal } = listening
  canvas.addEventListener("pointerdown", down, { signal }); canvas.addEventListener("pointermove", move, { signal }); canvas.addEventListener("pointerup", up, { signal })
  canvas.addEventListener("pointercancel", up, { signal }); canvas.addEventListener("pointerleave", leave, { signal }); canvas.addEventListener("dblclick", twice, { signal })
  canvas.addEventListener("wheel", wheel, { signal, passive: false }); canvas.addEventListener("touchstart", ours, { signal, passive: false }); canvas.addEventListener("touchmove", ours, { signal, passive: false })
  const sized = new ResizeObserver(() => { measure(); draw() })
  sized.observe(canvas)
  void document.fonts?.ready.then(() => { if (!signal.aborted) { nameParts(); wake() } })
  // It grows once it can be seen.
  const seen = new IntersectionObserver(([entry]) => { if (entry?.isIntersecting) { seen.disconnect(); if (opening !== null) wake() } }, { threshold: 0.15 })
  if (!still.matches) { opening = 0; size.fill(0) }
  seen.observe(canvas)

  return {
    show(next: MapLook) {
      const first = !look, renamed = !look || look.signs !== next.signs || look.marks !== next.marks
      if (first) { shown.set(next.values); share.set(next.values.map((v) => v / next.full)); next.lit.forEach((own, i) => { soil[i] = own ? 1 : 0; light[i] = own ? 1 : 0.13 }) }
      else if (look!.values !== next.values) turning = { from: shown.slice(), share: share.slice(), start: performance.now() }
      const elsewhere = !!look && look.picked !== next.picked
      look = next
      refocus()
      if (renamed) nameParts()
      if (elsewhere) reveal(next.picked)
      if (opening === null || opening) wake()
    },
    repaint() { inks = readInks(); stale = true; if (look && opening === null) wake() },
    /** Around the node that stands out, if it is in view. */
    zoom(by: number) {
      const at = spotOf(look!.picked), seen = focus !== null && at.x > 0 && at.x < width && at.y > 0 && at.y < height
      glideTo(around(seen ? at : { x: width / 2, y: height / 2 }, by))
    },
    whole: () => glideTo({ zoom: 1, shift: { x: 0, y: 0 } }),
    /** The relative that lies in a direction; where there is none, the nearest node there. */
    toward(from: number, right: number, down: number): number | null {
      const best = (list: number[], narrow: number) => list.reduce<{ to: number | null; cost: number }>((found, to) => {
        const x = px(to) - px(from), y = py(to) - py(from), length = Math.hypot(x, y) || 1, along = (x * right + y * down) / length, cost = length / along ** 2
        return to !== from && along > narrow && cost < found.cost ? { to, cost } : found
      }, { to: null, cost: Infinity }).to
      return best(near[from]!, 0.35) ?? best(places.map((_, i) => i), 0.6)
    },
    destroy() { listening.abort(); sized.disconnect(); seen.disconnect(); cancelAnimationFrame(frame); clearTimeout(resting) },
  }
}
export type ComboMap = ReturnType<typeof createMap>
