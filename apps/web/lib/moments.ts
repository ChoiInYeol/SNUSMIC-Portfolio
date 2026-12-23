import type { Market } from "@/lib/schemas"

import { HOURS, isMoving, localTime } from "./prices/session.ts"

/** The hours around a decision: made on a close, traded at the next open, read at any time of day. All text is in Korea's clock. */
const MINUTE = 60_000, DAY = 86_400_000
const PLACE = { KR: "국내", US: "미국" } as const
const FIRST = { KR: 45, US: 20 } as const // minutes after the open by which a first price has come, unless it is a holiday
const NIGHTLY = 12.5 * 60 // minutes from the Korean open to when the evening's update has long been out

const clock = (minute: number) => `${String(Math.floor(minute / 60)).padStart(2, "0")}:${String(minute % 60).padStart(2, "0")}`
/** 12.30 */
export const monthDay = (day: string) => day.slice(5).replace("-", ".")
export const weekday = (day: string) => "일월화수목금토"[new Date(day).getUTCDay()]!
/** The market's own calendar day at a moment, given in seconds as quotes have it. */
export const dayOf = (market: Market, seconds: number) => localTime(market, new Date(seconds * 1000)).day

/** When a market opens on one of its days. New York's clock moves in summer, so its hour is looked up. */
export function opening(market: Market, day: string): Date {
  const guess = new Date(`${day}T${market === "KR" ? "00:00" : "14:30"}:00Z`)
  return new Date(guess.getTime() + (HOURS[market].open - localTime(market, guess).minute) * MINUTE)
}

/** When it closes, in ms. */
export const closing = (market: Market, day: string) => opening(market, day).getTime() + (HOURS[market].close - HOURS[market].open) * MINUTE
/** Whether the session of `day` is behind us, and with it a trade meant for its open. */
export const isOver = (market: Market, day: string, now: Date) => now.getTime() >= closing(market, day)

/** 어제, 오늘, 내일, or the date when it is further away or the time now is not known. */
export function dayWord(day: string, now: Date | null): string {
  const away = now && Math.round((Date.parse(day) - Date.parse(localTime("KR", now).day)) / DAY)
  return away === -1 ? "어제" : away === 0 ? "오늘" : away === 1 ? "내일" : monthDay(day)
}

/** "오늘 23:30 미국 시가", "내일 09:00 국내 시가" */
export function openingText(market: Market, day: string, now: Date | null): string {
  const at = localTime("KR", opening(market, day))
  return `${dayWord(at.day, now)} ${clock(at.minute)} ${PLACE[market]} 시가`
}

/** The day after, or Monday: only for when the pipeline has not said which day is next. */
export function weekdayAfter(day: string): string {
  const next = new Date(Date.parse(day) + DAY)
  while (next.getUTCDay() % 6 === 0) next.setTime(next.getTime() + DAY)
  return next.toISOString().slice(0, 10)
}

/** `next` is the first Korean session after the data on the page. After this moment (ms) its evening's update should have replaced the page. */
export const lateAt = (next: string) => opening("KR", next).getTime() + NIGHTLY * MINUTE
export const isLate = (next: string, now: Date) => now.getTime() >= lateAt(next)

/** What a market's latest price is: one from the running session, or the close of the last. `short` is for where there is no room. */
export function stampOf(market: Market, seconds: number, now: Date): { live: boolean; text: string; short: string } {
  const day = dayOf(market, seconds), here = localTime(market, now), place = PLACE[market]
  const close = `${place} ${monthDay(day)} 종가`
  if (!isMoving(market, now)) return { live: false, text: close, short: close }
  if (day === here.day) {
    const at = clock(localTime("KR", new Date(seconds * 1000)).minute)
    return market === "KR" ? { live: true, text: `${place} ${at}, 20분 지연`, short: `${place} 20분 지연` } : { live: true, text: `${place} ${at}`, short: `${place} 실시간` }
  }
  if (here.minute >= HOURS[market].open + FIRST[market]) return { live: false, text: `${close}, 휴장`, short: `${place} 휴장` }
  return market === "KR" ? { live: false, text: `${close}, 첫 시세 09:20쯤`, short: `${place} 09:20부터` } : { live: false, text: close, short: close }
}
