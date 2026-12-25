import type { Market } from "@/lib/schemas"

import { closing, hoursOf, isMoving, isWeekend, localTime, opening, sessionAfter } from "./prices/session.ts"

/** The hours around a decision: made on a close, traded at the next open, read at any time of day. All text is in Korea's clock. */
const DAY = 86_400_000
export const PLACE: Record<Market, string> = { KR: "국내", US: "미국" }
const FIRST = 20, PATIENT = 45 // minutes after the Korean open: when a first price is due, and when it is no use promising one any longer

const clock = (minute: number) => `${String(Math.floor(minute / 60)).padStart(2, "0")}:${String(minute % 60).padStart(2, "0")}`
/** 12.30 */
export const monthDay = (day: string) => day.slice(5).replace("-", ".")
export const weekday = (day: string) => "일월화수목금토"[new Date(day).getUTCDay()]!
/** The market's own calendar day at a moment, given in seconds as quotes have it. */
export const dayOf = (market: Market, seconds: number) => localTime(market, new Date(seconds * 1000)).day

/** Whether the session of `day` is behind us, and with it a trade meant for its open. */
export const isOver = (market: Market, day: string, now: Date) => now.getTime() >= closing(market, day)

/** 어제, 오늘, 내일, or the date when it is further away or the time now is not known. */
export function dayWord(day: string, now: Date | null): string {
  const away = now && Math.round((Date.parse(day) - Date.parse(localTime("KR", now).day)) / DAY)
  return away === -1 ? "어제" : away === 0 ? "오늘" : away === 1 ? "내일" : monthDay(day)
}

/** When the markets open on a decision made from these closes, the first one first: "미국 오늘 23:30, 국내 내일 09:00". Without one that has opened. */
export function opensText(closes: { market: Market; as_of: string }[], now: Date | null): string {
  return closes.map(({ market, as_of }) => ({ market, at: opening(market, sessionAfter(market, as_of)) }))
    .filter(({ at }) => !now || at > now.getTime()).sort((a, b) => a.at - b.at)
    .map(({ market, at }) => {
      const { day, minute } = localTime("KR", new Date(at)), word = dayWord(day, now)
      return `${PLACE[market]} ${word === monthDay(day) ? `${word}(${weekday(day)})` : word} ${clock(minute)}`
    }).join(", ")
}

/** `next` is the first Korean session after the data on the page. At this moment (ms) its evening's update has long been out. */
export const lateAt = (next: string) => Date.parse(`${next}T21:30:00+09:00`)
/** A week later nothing is late any more: the updates have ended, and what the page holds is a record, not advice. */
export const endedAt = (next: string) => lateAt(next) + 7 * DAY
export type Age = "fresh" | "late" | "ended"
/** For a page that waits for the evening of `next` and still shows the one of `asOf`. */
export const lateText = (next: string, asOf: string) => `${monthDay(next)} 종가로 한 판단이 아직 올라오지 않았습니다. 지금 보이는 것은 ${monthDay(asOf)} 종가까지의 내용입니다.`
export const ageOf = (next: string, now: Date): Age => (now.getTime() >= endedAt(next) ? "ended" : now.getTime() >= lateAt(next) ? "late" : "fresh")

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
  const last = seconds * 1000 >= closing(market, day) ? `${place} ${monthDay(day)} 종가` : `${place} ${monthDay(korea.day)} ${clock(korea.minute)}`
  const today = hoursOf(market, here.day)
  if (!today && !isWeekend(here.day)) return { live: false, text: `${last}, 휴장`, short: `${place} 휴장` }
  if (market === "KR" && today && day !== here.day && here.minute >= today.open && here.minute < today.open + PATIENT) {
    const first = clock(today.open + FIRST)
    return { live: false, text: `${last}, 첫 시세 ${first}쯤`, short: `${place} ${first}부터` }
  }
  return { live: false, text: last, short: last }
}
