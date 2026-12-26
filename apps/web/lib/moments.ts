import type { Market } from "@/lib/schemas"

import { closing, hoursOf, isMoving, isWeekend, localTime, opening, sessionAfter } from "./prices/session.ts"

/** The hours around a decision: made on a close, traded at the next open, read at any time of day. All text is in Korea's clock. */
const DAY = 86_400_000
export const PLACE: Record<Market, string> = { KR: "국내", US: "미국" }
const FIRST = 20, PATIENT = 45 // minutes after the Korean open: when a first price is due, and when it is no use promising one any longer

const clock = (minute: number) => `${String(Math.floor(minute / 60)).padStart(2, "0")}:${String(minute % 60).padStart(2, "0")}`
/** 12.30 */
export const monthDay = (day: string) => day.slice(5).replace("-", ".")
const weekday = (day: string) => "일월화수목금토"[new Date(day).getUTCDay()]!
/** 12.30(수) */
export const dayText = (day: string) => `${monthDay(day)}(${weekday(day)})`
/** A moment on Korea's clock, given in seconds as quotes have it: "12.26 13:31". */
export function momentText(seconds: number): string {
  const { day, minute } = localTime("KR", new Date(seconds * 1000))
  return `${monthDay(day)} ${clock(minute)}`
}
/** The market's own calendar day at such a moment. */
export const dayOf = (market: Market, seconds: number) => localTime(market, new Date(seconds * 1000)).day

/** Whether the session of `day` is behind us, and with it a trade meant for its open. */
export const isOver = (market: Market, day: string, now: Date) => now.getTime() >= closing(market, day)

/** 어제, 오늘, 내일, or 12.30(수) when it is further away or the time now is not known. */
export function dayWord(day: string, now: Date | null): string {
  const away = now && Math.round((Date.parse(day) - Date.parse(localTime("KR", now).day)) / DAY)
  return away === -1 ? "어제" : away === 0 ? "오늘" : away === 1 ? "내일" : dayText(day)
}

/** When a market opens on one of its days: "오늘 23:30", "12.28(월) 23:30". */
export function openWord(market: Market, day: string, now: Date | null): string {
  const here = localTime("KR", new Date(opening(market, day)))
  return `${dayWord(here.day, now)} ${clock(here.minute)}`
}

/** A list that stands on this close of this market, which is the one that decides. */
type Closed = { market: Market; as_of: string }
/** The day, in Korea, whose evening brings the update with this market's close of `day`: a weekday, and for New York, which closes in the morning here, a later one. */
export function eveningOf(market: Market, day: string): string {
  let evening = day
  if (market === "US") do evening = new Date(Date.parse(evening) + DAY).toISOString().slice(0, 10)
  while (isWeekend(evening))
  return evening
}
/** When (ms) a day begins in Korea, and when the update of its evening has long been out. */
export const midnight = (day: string) => Date.parse(`${day}T00:00:00+09:00`)
export const outBy = (evening: string) => midnight(evening) + 21.5 * 3_600_000
/** When the update with the market's next close has long been out. */
export const lateAt = ({ market, as_of }: Closed) => outBy(eveningOf(market, sessionAfter(market, as_of)))
/** A week later the updates have ended, and what the page holds is a record, not advice. */
export const endedAt = (list: Closed) => lateAt(list) + 7 * DAY

/**
 * What a market's latest price is: one from the running session, a close, or one from before a close that this page has
 * not seen yet. Yahoo stamps the last price of a session with the time of its close or later. `short` is for where
 * there is no room.
 */
export function stampOf(market: Market, seconds: number, now: Date): { live: boolean; text: string; short: string } {
  const day = dayOf(market, seconds), here = localTime(market, now), korea = localTime("KR", new Date(seconds * 1000)), place = PLACE[market]
  if (day === here.day && isMoving(market, now)) {
    const at = `${place} ${clock(korea.minute)}`
    return market === "KR" ? { live: true, text: `${at}, 20분 지연`, short: `${place} 20분 지연` } : { live: true, text: at, short: `${place} 실시간` }
  }
  const last = seconds * 1000 >= closing(market, day) ? `${place} ${monthDay(day)} 종가` : `${place} ${momentText(seconds)}`
  const today = hoursOf(market, here.day)
  if (!today && !isWeekend(here.day)) return { live: false, text: `${last}, 휴장`, short: `${place} 휴장` }
  if (market === "KR" && today && day !== here.day && here.minute >= today.open && here.minute < today.open + PATIENT) {
    const first = clock(today.open + FIRST)
    return { live: false, text: `${last}, 첫 시세 ${first}쯤`, short: `${place} ${first}부터` }
  }
  return { live: false, text: last, short: last }
}
