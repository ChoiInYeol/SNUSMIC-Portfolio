"use client"

import { cn } from "@workspace/ui/lib/utils"
import { useSyncExternalStore } from "react"

import { LiveStamp } from "@/components/live/live"
import { date, pct } from "@/lib/format"
import { gapNow, type Gap } from "@/lib/gap"
import { useQuote } from "@/lib/prices/use-quote"
import { daysTo, FUND_OF, monthDay, toLine } from "@/lib/trend"

type Index = Gap & { key: keyof typeof FUND_OF }

/** Where the index stands against its 200-day average: at the published close, then at the latest price. */
export function GapNow({ index }: { index: Index }) {
  const fund = FUND_OF[index.key], live = gapNow(index, useQuote(fund), "KR"), now = live?.gap ?? index.gap
  return (
    <dl className="flex flex-col items-end gap-0.5 text-right">
      <dt className="text-xs text-muted-foreground">200일선 대비</dt>
      <dd key={now} className={cn("text-xl font-semibold tabular-nums motion-safe:animate-in motion-safe:duration-700 motion-safe:fade-in-40", now > 0 ? "text-up" : "text-down")}>{pct(now)}</dd>
      <dd>{live ? <LiveStamp of={fund} market="KR" /> : <span className="text-xs text-muted-foreground tabular-nums">{date(index.as_of)} 종가</span>}</dd>
    </dl>
  )
}

/** The rise or fall that would bring the index onto its average. */
export function ToAverage({ index }: { index: Index }) {
  return <>{pct(toLine(gapNow(index, useQuote(FUND_OF[index.key]), "KR")?.gap ?? index.gap))}</>
}

const never = () => () => {}

/** "12월 30일 종가, 6일 뒤": the days are added in the browser, since the page is built once a day. A week past the day the updates have ended. */
export function NextDecision({ day }: { day: string }) {
  const left = useSyncExternalStore(never, () => daysTo(day), () => null)
  if (left !== null && left < -7) return <>없음, 갱신 종료</>
  return <>{monthDay(day)} 종가{left !== null && left >= 0 && `, ${left === 0 ? "오늘" : `${left}일 뒤`}`}</>
}
