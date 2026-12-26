import type { Industry, Market, Sector, Stage } from "./schemas.ts"

/**
 * Industries going round: strong or weak (median RS of their shares against 50) and rising or falling (against a month
 * before). The map, the list of changes and the industry pages all count with what is here. A frame is one moment: the end
 * of each finished week, and today as the last one.
 */
export const YEAR = 52 // weeks the map goes back
const MONTH = 4 // weeks a change is measured over
const NONE = "00" // a week without a rank; RS itself starts at 1
export const MARKET_NAME: Record<Market, string> = { KR: "국내", US: "미국" }
/** Said once on every page that shows an RS. */
export const RS_TEXT = "RS는 최근 1년 주가가 같은 시장의 다른 종목보다 얼마나 강했는지를 1~99로 나타내며, 99가 가장 강합니다."
/** 12월 18일 */
export const dayText = (day: string) => `${Number(day.slice(5, 7))}월 ${Number(day.slice(8))}일`

/** naver-stock names a stage the same way: where nothing moved, a strong industry still leads and a weak one still trails. */
export const stageOf = (rs: number, change: number): Stage => (rs >= 50 ? (change >= 0 ? "주도" : "둔화") : change > 0 ? "개선" : "부진")
/** What a reader sees for the data's own names. */
export const STAGE_NAME: Record<Stage, string> = { 주도: "강세 지속", 둔화: "강세 둔화", 개선: "회복 중", 부진: "약세 지속" }
export const STAGE_TEXT: Record<Stage, string> = {
  주도: "강하고 더 강해지는 업종",
  둔화: "강하지만 약해지는 업종",
  개선: "약하지만 강해지는 업종",
  부진: "약하고 더 약해지는 업종",
}

export type RotationRow = {
  name: string
  stocks: number
  stage: Stage
  rs: number
  before: number // a month ago
  return_1m: number | null
  return_3m: number | null
  breadth: number | null // % of its shares above their 50-day average, at the last finished week
  path: string // RS at the end of each week, two digits a week, for the weeks shown and the month before them
  calls: { targets: number; hits: number } // the clubs' buy reports with a target, and how many reached it
}
export type Rotation = {
  market: Market
  dates: string[] // of the frames
  index: number[] // every ranked share, equally weighted, per frame; today repeats the last week
  breadth: number // % of the shares above their 50-day average, at the last finished week
  rows: RotationRow[] // strongest first
}

export function rotationOf(market: Market, asOf: string, now: Industry[], past: { weeks: string[]; all: (number | null)[]; industries: Sector[] }): Rotation {
  // On a Friday evening the week that just ended and today are the same day: today's figures stand.
  const weeks = past.weeks.filter((day) => day < asOf), end = weeks.length, start = Math.max(0, end - YEAR)
  const lines = new Map(past.industries.map((line) => [line.name, line]))
  const index = past.all.slice(start, end).map((v) => v ?? 100)
  let above = 0, counted = 0
  const rows = now.map((i): RotationRow => {
    const line = lines.get(i.name), breadth = line?.breadth[end - 1] ?? null
    if (breadth != null) { above += breadth * i.stocks; counted += i.stocks }
    const path = line ? line.rs.slice(Math.max(0, start - MONTH), end).map((v) => (v == null ? NONE : String(Math.min(99, Math.max(1, Math.round(v)))).padStart(2, "0"))).join("") : ""
    return {
      name: i.name, stocks: i.stocks, stage: i.stage, rs: i.rs, before: i.rs_month_ago, return_1m: i.return_1m, return_3m: i.return_3m, breadth, path,
      calls: { targets: line?.score.with_target ?? 0, hits: line?.score.target_hits ?? 0 },
    }
  })
  return { market, dates: [...weeks.slice(start), asOf], index: [...index, index.at(-1) ?? 100], breadth: counted ? Math.round(above / counted) : 0, rows }
}

export const decode = (path: string): (number | null)[] => (path.match(/../g) ?? []).map((two) => (two === NONE ? null : Number(two)))

export type Frame = { rs: number; change: number; stage: Stage } | null // null: the industry had no rank yet

/** An industry at every frame; `count` is the number of frames, today included. */
export function framesOf(row: RotationRow, count: number): Frame[] {
  const weekly = decode(row.path), lead = weekly.length - (count - 1) // weeks known before the first frame
  return Array.from({ length: count }, (_, i): Frame => {
    if (i === count - 1) return { rs: row.rs, change: row.rs - row.before, stage: row.stage }
    const rs = weekly[lead + i], before = weekly[lead + i - MONTH]
    return rs == null || before == null ? null : { rs, change: rs - before, stage: stageOf(rs, rs - before) }
  })
}

/** How many weeks in a row, up to today, `values` has been on the side of 50 it is on now. Null when it never was on the other. */
export function weeksOnSide(values: (number | null)[], today: number): number | null {
  const strong = today >= 50
  for (let i = values.length - 1, n = 0; i >= 0; i--, n++) {
    const v = values[i]
    if (v == null || v >= 50 !== strong) return n
  }
  return null
}

export type Move = { name: string; from: Stage; to: Stage; before: number; rs: number }
export type Changes = { since: number; entered: Move[]; turning: Move[]; left: Move[] } // since: the frame compared with

/** The frame about `weeks` weeks before today: a finished week, and never the few days since the last one. */
export function frameBefore(dates: string[], weeks: number): number {
  const latest = Date.parse(dates.at(-1)!) - (7 * weeks - 2) * 86_400_000
  return Math.max(0, dates.filter((day) => Date.parse(day) <= latest).length - 1)
}

const CLEAR = 3 // points of RS
export const FEW = 5 // of each kind, listed and drawn before a reader asks for more

/**
 * Which industries became leaders, which turned up, and which stopped leading since then; the largest moves come first.
 * A stage compares with a month ago, so it can also change while RS stands still or goes the other way: those are left out.
 */
export function changesOf({ dates, rows }: Pick<Rotation, "dates" | "rows">, weeks: number): Changes {
  const at = frameBefore(dates, weeks)
  const moves = rows.flatMap((row): Move[] => {
    const then = framesOf(row, dates.length)[at]
    return then && then.stage !== row.stage ? [{ name: row.name, from: then.stage, to: row.stage, before: then.rs, rs: row.rs }] : []
  }).sort((a, b) => Math.abs(b.rs - b.before) - Math.abs(a.rs - a.before))
  const rose = moves.filter((m) => m.rs - m.before >= CLEAR), fell = moves.filter((m) => m.before - m.rs >= CLEAR)
  return { since: at, entered: rose.filter((m) => m.to === "주도"), turning: rose.filter((m) => m.to === "개선"), left: fell.filter((m) => m.from === "주도") }
}
