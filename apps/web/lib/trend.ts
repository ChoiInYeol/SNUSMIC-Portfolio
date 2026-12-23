import type { Quote } from "@/lib/prices/contract"
import type { TrendIndex } from "@/lib/schemas"

import { localTime } from "./prices/session.ts"

export const stateWord = (up: boolean) => (up ? "추세장" : "하락장")

/** 12월 30일 */
export function monthDay(day: string): string {
  const [, month, date] = day.split("-").map(Number)
  return `${month}월 ${date}일`
}

/** The last month end has passed without a decision: the market data stopped arriving. */
export const overdue = (index: Pick<TrendIndex, "next">, asOf: string) => index.next < asOf

/** The fund whose price the rule's own series follows (verdict/market/index_trend.py FUNDS), by the key it is quoted under. The KOSPI itself is another index. */
export const FUND_OF = { KOSPI200: "KODEX200", KOSDAQ150: "KODEX150" } as const

const DAY = 86_400_000
const dayOf = (day: string) => Date.parse(day) / DAY
/** The Monday to Friday after `day`. */
const nextWeekday = (day: string) => { const at = dayOf(day), weekday = new Date(at * DAY).getUTCDay(); return at + (weekday === 5 ? 3 : weekday === 6 ? 2 : 1) }

/**
 * How far the index stands from its average at the latest price, in %, against the average of the last close.
 * A quote knows one earlier close only, so this holds just for the session right after `asOf`; null for any other day.
 */
export function gapNow(gap: number, asOf: string, quote: Pick<Quote, "price" | "previous" | "at"> | undefined): number | null {
  if (!quote?.previous || dayOf(localTime("KR", new Date(quote.at * 1000)).day) !== nextWeekday(asOf)) return null
  return ((1 + gap / 100) * (quote.price / quote.previous) - 1) * 100
}

/** The change, in %, that would bring something `gap` % away from a line onto it. */
export const toLine = (gap: number) => (1 / (1 + gap / 100) - 1) * 100

/** Whole days from today (in Seoul) to a day. */
export const daysTo = (day: string, now = new Date()) => dayOf(day) - dayOf(localTime("KR", now).day)
