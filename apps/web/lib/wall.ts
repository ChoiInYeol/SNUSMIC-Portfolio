import { median } from "./intervals.ts"
import type { Bucket, Report } from "./schemas.ts"

/** The wall's logic without its looks: which reports it holds, their order and groups, and moving between squares. */
export type Basis = "now" | "peak"
export type Grouping = "year" | "industry" | "club"
export type WallReport = Report & { date: string }

/** What can become of a report, coldest first. `fill` is its material in globals.css, `slug` its name in the address. */
export const RESULTS: { key: Bucket; slug: string; label: string; fill: string }[] = [
  { key: "Wrecked", slug: "wrecked", label: "-30% 미만", fill: "verdict-wrecked" },
  { key: "Drawdown", slug: "loss", label: "-30~0%", fill: "verdict-drawdown" },
  { key: "Positive", slug: "gain", label: "0~30%", fill: "verdict-positive" },
  { key: "Winner", slug: "winner", label: "30~100%", fill: "verdict-winner" },
  { key: "Double", slug: "double", label: "2~4배", fill: "verdict-double" },
  { key: "Multibagger", slug: "multi", label: "4~10배", fill: "verdict-multi" },
  { key: "Tenbagger", slug: "ten", label: "10배 이상", fill: "verdict-ten" },
  { key: "No quote", slug: "none", label: "시세 없음", fill: "verdict-none" },
]
export const DOUBLED = 4, GOLD = 5, TEN = 6, UNPRICED = 7 // positions in RESULTS

const position = new Map(RESULTS.map((r, i) => [r.key, i]))
export const resultOf = (r: Report, basis: Basis) => position.get(basis === "peak" ? r.bucket_peak : r.bucket)!
export const valueOf = (r: Report, basis: Basis) => (basis === "peak" ? r.peak_pct : r.return_pct)

/** Dated buy reports since the scoring began, oldest first: a square's number is its place in this list. */
export function wallRows(rows: Report[], club?: string): WallReport[] {
  return rows
    .filter((r): r is WallReport => r.modern && r.stance === "buy" && r.date !== null && (!club || r.club === club))
    .sort((a, b) => (a.date === b.date ? (a.id < b.id ? -1 : 1) : a.date < b.date ? -1 : 1))
}

/** A group's best report: its square, name and return. */
export type Best = { at: number; name: string; value: number }
export type Group = { key: string; name: string; items: number[]; doubled: number; best: Best | null }

/** What the server sends so that every square is in the page's HTML: a digit per report, and a caption per year. */
export type Seed = { now: string; peak: string; years: { year: string; size: number; now: Omit<Group, "key" | "name" | "items">; peak: Omit<Group, "key" | "name" | "items"> }[] }

const summary = (rows: WallReport[], items: number[], basis: Basis) => {
  let best: Best | null = null, doubled = 0
  for (const at of items) {
    const value = valueOf(rows[at]!, basis)
    if (value == null) continue
    if (resultOf(rows[at]!, basis) >= DOUBLED) doubled++
    if (!best || value > best.value) best = { at, name: rows[at]!.name, value }
  }
  return { doubled, best }
}

/** What stands beside a group: how many of how many, and its best report. */
export type Caption = { part: number; whole: number; best: Best | null }

/** Reports that doubled among those lit; when a result was picked, the lit ones among all. */
export function captionsOf(groups: Group[], rows: WallReport[] | null, lit: Uint8Array | null, basis: Basis, picked: boolean): Caption[] {
  return groups.map((g) => {
    if (!rows || !lit) return { part: g.doubled, whole: g.items.length, best: g.best }
    const items = g.items.filter((at) => lit[at]), { doubled, best } = summary(rows, items, basis)
    return picked ? { part: items.length, whole: g.items.length, best } : { part: doubled, whole: items.length, best }
  })
}

export function seedOf(rows: WallReport[]): Seed {
  const codes = (basis: Basis) => rows.map((r) => resultOf(r, basis)).join("")
  const years = groupsOf(rows, "year", "now", {}).map((g) => ({
    year: g.key, size: g.items.length, now: summary(rows, g.items, "now"), peak: summary(rows, g.items, "peak"),
  }))
  return { now: codes("now"), peak: codes("peak"), years }
}

/** The groups by year before the reports themselves have arrived. */
export function seedGroups(seed: Seed, basis: Basis): Group[] {
  let start = 0
  return seed.years.map((y) => {
    const items = Array.from({ length: y.size }, (_, k) => start + k)
    start += y.size
    return { key: y.year, name: y.year, items, ...y[basis] }
  })
}

export type Naming = { industry?: (r: Report) => string | null; club?: (key: string) => string }
const REST = "그 밖의 업종", ABROAD = "미국 종목"

/**
 * Years run in order and keep the order of publication. Industries and clubs put the best results first, and the group
 * with the most doubled reports on top: that is where the winners came from. Industries with a handful of reports share a row.
 */
export function groupsOf(rows: WallReport[], by: Grouping, basis: Basis, naming: Naming): Group[] {
  const nameOf = (r: WallReport) => by === "year" ? r.date.slice(0, 4)
    : by === "club" ? naming.club?.(r.club) ?? r.club
    : r.market === "US" ? ABROAD : naming.industry?.(r) ?? REST
  const lists = new Map<string, number[]>()
  rows.forEach((r, at) => {
    const name = nameOf(r), list = lists.get(name)
    if (list) list.push(at)
    else lists.set(name, [at])
  })
  if (by === "industry") {
    const few = Math.max(3, Math.round(rows.length * 0.012))
    const rest = lists.get(REST) ?? []
    for (const [name, list] of lists) if (name !== REST && name !== ABROAD && list.length < few) { rest.push(...list); lists.delete(name) }
    if (rest.length) lists.set(REST, rest)
  }
  const worth = (at: number) => valueOf(rows[at]!, basis) ?? -Infinity
  const groups = [...lists].map(([name, items]) => {
    if (by !== "year") items.sort((a, b) => worth(b) - worth(a) || a - b)
    return { key: name, name, items, ...summary(rows, items, basis) }
  })
  if (by === "year") return groups
  const last = (g: Group) => Number(g.name === REST)
  return groups.sort((a, b) => last(a) - last(b) || b.doubled - a.doubled || b.items.length - a.items.length)
}

export type Tally = { reports: number; targets: number; hits: number; median: number | null; doubled: number }
/** The numbers above the wall for the squares that are lit; with none dimmed they are the site's published scores. */
export function tally(rows: Report[], basis: Basis): Tally {
  const values: number[] = []
  let targets = 0, hits = 0, doubled = 0
  for (const r of rows) {
    const value = valueOf(r, basis)
    if (value != null) values.push(value)
    if (r.target_hit != null) targets++
    if (r.target_hit) hits++
    if (value != null && resultOf(r, basis) >= DOUBLED) doubled++
  }
  return { reports: rows.length, targets, hits, median: median(values), doubled }
}

/** Where every square stands: left and top edges in the grid, in pixels, by square number. */
export type Places = { x: Float32Array; y: Float32Array }
/** The box a group's squares wrap in, as laid out by the browser. */
export type Box = { left: number; top: number; width: number }

export function placesOf(groups: Group[], boxes: Box[], size: number, gap: number, total: number): Places {
  const x = new Float32Array(total), y = new Float32Array(total), pitch = size + gap
  groups.forEach((g, n) => {
    const box = boxes[n]!
    const line = Math.max(1, Math.floor((box.width + gap + 0.01) / pitch)) // how many `repeat(auto-fill, size)` fits
    g.items.forEach((at, k) => {
      x[at] = box.left + (k % line) * pitch
      y[at] = box.top + Math.floor(k / line) * pitch
    })
  })
  return { x, y }
}

/** The square nearest to a point, among those that `may` be picked, no further than `reach` pixels from its middle. */
export function nearest(places: Places, size: number, px: number, py: number, reach: number, may?: (at: number) => boolean): number | null {
  let found: number | null = null, least = reach * reach
  for (let at = 0; at < places.x.length; at++) {
    const dx = places.x[at]! + size / 2 - px, dy = places.y[at]! + size / 2 - py
    const d = dx * dx + dy * dy
    if (d < least && (!may || may(at))) { found = at; least = d }
  }
  return found
}

/** Where a key leads from a square. Dimmed squares are passed over; null where there is nothing further. */
export function step(key: string, from: number, groups: Group[], places: Places, lit?: (at: number) => boolean): number | null {
  const open = (list: number[]) => (lit ? list.filter(lit) : list)
  const group = groups.findIndex((g) => g.items.includes(from))
  if (group < 0) return null
  if (key === "ArrowRight" || key === "ArrowLeft") {
    const all = groups.flatMap((g) => g.items), here = all.indexOf(from), way = key === "ArrowRight" ? 1 : -1
    for (let i = here + way; i >= 0 && i < all.length; i += way) if (!lit || lit(all[i]!)) return all[i]!
    return null
  }
  if (key === "ArrowDown" || key === "ArrowUp") {
    const way = key === "ArrowDown" ? 1 : -1, x0 = places.x[from]!, y0 = places.y[from]!
    let found: number | null = null, line = Infinity, off = Infinity
    for (const g of groups) for (const at of open(g.items)) {
      const down = (places.y[at]! - y0) * way, across = Math.abs(places.x[at]! - x0)
      if (down < 1 || down > line || (down === line && across >= off)) continue
      found = at; line = down; off = across
    }
    return found
  }
  if (key === "Home" || key === "End") return open(groups[group]!.items).at(key === "Home" ? 0 : -1) ?? null
  if (key === "PageDown" || key === "PageUp") {
    const way = key === "PageDown" ? 1 : -1
    for (let n = group + way; n >= 0 && n < groups.length; n += way) {
      const first = open(groups[n]!.items)[0]
      if (first !== undefined) return first
    }
  }
  return null
}
