"use client"

import { cn } from "@workspace/ui/lib/utils"
import { useSyncExternalStore } from "react"

import { LiveStamp } from "@/components/live/live"
import { date, pct } from "@/lib/format"
import { useQuote } from "@/lib/prices/use-quote"
import { daysTo, FUND_OF, gapNow, toLine } from "@/lib/trend"

type Index = { key: keyof typeof FUND_OF; gap: number; as_of: string }

/** Where the index stands against its 200-day average: at the published close, then at the latest price. */
export function GapNow({ index: { key, gap, as_of } }: { index: Index }) {
  const live = gapNow(gap, as_of, useQuote(FUND_OF[key])), now = live ?? gap
  return (
    <dl className="flex flex-col items-end gap-0.5 text-right">
      <dt className="text-xs text-muted-foreground">200일선 대비</dt>
      <dd key={now} className={cn("text-xl font-semibold tabular-nums motion-safe:animate-in motion-safe:duration-700 motion-safe:fade-in-40", now > 0 ? "text-up" : "text-down")}>{pct(now)}</dd>
      <dd>{live === null ? <span className="text-xs text-muted-foreground tabular-nums">{date(as_of)} 종가</span> : <LiveStamp of={FUND_OF[key]} market="KR" />}</dd>
    </dl>
  )
}

/** The rise or fall that would bring the index onto its average. */
export function ToAverage({ index: { key, gap, as_of } }: { index: Index }) {
  return <>{pct(toLine(gapNow(gap, as_of, useQuote(FUND_OF[key])) ?? gap))}</>
}

const never = () => () => {}

/** ", 6일 뒤": added in the browser, since the page itself is built once a day. */
export function DaysLeft({ day }: { day: string }) {
  const left = useSyncExternalStore(never, () => daysTo(day), () => null)
  return left === null || left < 0 ? null : <>, {left === 0 ? "오늘" : `${left}일 뒤`}</>
}
