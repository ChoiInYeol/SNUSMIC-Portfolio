import type { Quote } from "@/lib/prices/contract"
import type { Close, Market } from "@/lib/schemas"

import calendar from "../../data/calendar.json" with { type: "json" }

/**
 * When the two exchanges trade, for the browser and for the price routes. Holidays and unusual hours come from the
 * pipeline's own calendar (verdict/prices/calendars.py), so that both say the same about a day.
 */
const MINUTE = 60_000, DAY = 86_400_000
const ZONE = { KR: "Asia/Seoul", US: "America/New_York" } as const
const USUAL = { KR: { open: 9 * 60, close: 15 * 60 + 30 }, US: { open: 9 * 60 + 30, close: 16 * 60 } } as const
const UNUSUAL: Record<Market, { closed: string[]; hours: Record<string, number[]> }> = calendar
/** Minutes after the open and after the close between which the prices change: Yahoo's Korean ones come twenty minutes late. */
const DELAY = { KR: { first: 15, last: 25 }, US: { first: 0, last: 5 } } as const

const clocks = Object.fromEntries(
  Object.entries(ZONE).map(([market, timeZone]) => [
    market,
    new Intl.DateTimeFormat("en-CA", { timeZone, year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hourCycle: "h23" }),
  ])
) as Record<Market, Intl.DateTimeFormat>

/** The date and minute of the day where the market is. */
export function localTime(market: Market, at: Date): { day: string; minute: number } {
  const part = Object.fromEntries(clocks[market].formatToParts(at).map((p) => [p.type, p.value]))
  return { day: `${part.year}-${part.month}-${part.day}`, minute: Number(part.hour) * 60 + Number(part.minute) }
}

export const isWeekend = (day: string) => new Date(day).getUTCDay() % 6 === 0

/** When the market opens and closes on a day, in minutes of its own clock; null when it does not trade. */
export function hoursOf(market: Market, day: string): { open: number; close: number } | null {
  if (isWeekend(day) || UNUSUAL[market].closed.includes(day)) return null
  const [open, close] = UNUSUAL[market].hours[day] ?? []
  return open !== undefined && close !== undefined ? { open, close } : USUAL[market]
}

/** A minute of the market's day, in ms. New York's clock moves in summer, so its hour is looked up. */
function moment(market: Market, day: string, minute: number): number {
  const guess = Date.parse(`${day}T${market === "KR" ? "03" : "17"}:00:00Z`)
  return guess + (minute - localTime(market, new Date(guess)).minute) * MINUTE
}

/** When a market opens and closes on one of its days, in ms. */
export const opening = (market: Market, day: string) => moment(market, day, (hoursOf(market, day) ?? USUAL[market]).open)
export const closing = (market: Market, day: string) => moment(market, day, (hoursOf(market, day) ?? USUAL[market]).close)

/** The first day after `day` on which the market trades. */
export function sessionAfter(market: Market, day: string): string {
  let next = day
  do next = new Date(Date.parse(next) + DAY).toISOString().slice(0, 10)
  while (!hoursOf(market, next))
  return next
}

/**
 * The close before the session a quote is from: ours when that session follows it, for the one Yahoo states can be of an
 * older day (the KOSDAQ's on 2026-12-24 was two sessions late).
 */
export function closeBefore(market: Market, quote: Pick<Quote, "at" | "previous">, closes: readonly Close[] = []): number | null {
  const { day } = localTime(market, new Date(quote.at * 1000)), before = closes.filter((c) => c.day < day).at(-1)
  return before && sessionAfter(market, before.day) === day ? before.close : quote.previous
}

/** Whether the market's prices can change at a moment. */
export function isMoving(market: Market, at = new Date()): boolean {
  const { day, minute } = localTime(market, at), hours = hoursOf(market, day)
  return hours !== null && minute >= hours.open + DELAY[market].first && minute < hours.close + DELAY[market].last
}

/** When they start to again, in ms. */
export function movesAt(market: Market, at = new Date()): number {
  const { day } = localTime(market, at)
  let next = hoursOf(market, day) ? day : sessionAfter(market, day)
  for (;;) {
    const start = opening(market, next) + DELAY[market].first * MINUTE
    if (start > at.getTime()) return start
    next = sessionAfter(market, next)
  }
}

/**
 * How long the CDN may hand out a price, as [fresh, stale] in seconds: `moving` while one of the markets trades, else
 * `still`, but never past the moment the next one starts to move.
 */
export function shelfLife(markets: Market[], moving: [number, number], still: [number, number], at = new Date()): [number, number] {
  if (markets.some((market) => isMoving(market, at))) return moving
  const rest = Math.floor((Math.min(...markets.map((market) => movesAt(market, at))) - at.getTime()) / 1000)
  return [Math.min(still[0], rest), Math.max(0, Math.min(still[1], rest - still[0]))]
}
