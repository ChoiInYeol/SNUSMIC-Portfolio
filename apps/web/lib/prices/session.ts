import type { Market } from "@/lib/schemas"

export const HOURS = {
  KR: { zone: "Asia/Seoul", open: 9 * 60, close: 15 * 60 + 30 },
  US: { zone: "America/New_York", open: 9 * 60 + 30, close: 16 * 60 },
} as const
/** Korean prices from Yahoo are about twenty minutes late, so they still change after the close. */
const LATE = { KR: 25, US: 5 } as const

const clocks = Object.fromEntries(
  Object.entries(HOURS).map(([market, { zone }]) => [
    market,
    new Intl.DateTimeFormat("en-CA", { timeZone: zone, year: "numeric", month: "2-digit", day: "2-digit", weekday: "short", hour: "2-digit", minute: "2-digit", hourCycle: "h23" }),
  ])
) as Record<Market, Intl.DateTimeFormat>

/** The date and minute of the day where the market is. */
export function localTime(market: Market, at: Date): { day: string; minute: number; weekend: boolean } {
  const part = Object.fromEntries(clocks[market].formatToParts(at).map((p) => [p.type, p.value]))
  return { day: `${part.year}-${part.month}-${part.day}`, minute: Number(part.hour) * 60 + Number(part.minute), weekend: part.weekday === "Sat" || part.weekday === "Sun" }
}

/** Whether prices are moving now. Holidays count as open: asking for an unchanged price a few times costs nothing. */
export function isMoving(market: Market, at = new Date()): boolean {
  const { minute, weekend } = localTime(market, at)
  return !weekend && minute >= HOURS[market].open && minute < HOURS[market].close + LATE[market]
}
