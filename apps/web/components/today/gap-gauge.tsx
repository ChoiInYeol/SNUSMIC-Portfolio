"use client"

import { Badge } from "@workspace/ui/components/badge"
import { cn } from "@workspace/ui/lib/utils"

import { LiveStamp, Tick, useFresh } from "@/components/live/live"
import { Signed } from "@/components/signed"
import { num, pct } from "@/lib/format"
import { gapNow, leaning, type Gap } from "@/lib/gap"
import { monthDay, weekday } from "@/lib/moments"
import { INSTRUMENTS, type InstrumentKey } from "@/lib/prices/instruments"

/** Where the index stands against the line that decides: the published close as a ring, the price now as a dot. */
export function GapGauge({ index, published, average, next, decides }: {
  index: InstrumentKey
  published: Gap
  average: number
  /** The session after the published close. */
  next: string
  /** The day whose close decides. */
  decides: string
}) {
  const { market, name } = INSTRUMENTS[index]
  const quote = useFresh(index), now = gapNow(published, quote, market, next)
  const gap = now?.gap ?? published.gap, side = leaning(gap), moved = Math.abs(gap - published.gap) >= 0.05
  const reach = Math.ceil(Math.max(Math.abs(gap), Math.abs(published.gap), 5) / 5) * 5 + 5
  const at = (value: number) => `${50 + (value / reach) * 50}%`
  const verdict = side === null ? "종가에 달림" : side === "up" ? "주식" : "올웨더"
  const close = `${monthDay(published.as_of)} 종가`

  return (
    <figure className="flex flex-col gap-4">
      <figcaption className="flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
        <div className="flex flex-col gap-0.5">
          <span className="text-xs text-muted-foreground">{name}, {average}일선 대비</span>
          <Tick value={gap} className="text-4xl leading-none font-bold tracking-tight"><Signed value={gap} /></Tick>
        </div>
        <div className="flex flex-col gap-1.5 sm:items-end">
          <span className="text-xs text-muted-foreground">{moved ? "지금" : close} 기준으로 판단하면</span>
          <span className="flex items-center gap-2 text-xl leading-none font-bold tracking-tight">{verdict} <Badge variant="outline">미정</Badge></span>
        </div>
      </figcaption>
      <div className="flex flex-col gap-1.5">
        <div
          role="img" className="relative h-3"
          aria-label={`${name}는 ${average}일선보다 ${pct(Math.abs(gap), 1, false)} ${gap > 0 ? "높습니다" : "낮습니다"}. ${close}에는 ${pct(published.gap)}였습니다. ${average}일선 위면 주식, 아래면 올웨더입니다.`}
        >
          <span className="absolute inset-0 flex gap-0.5 overflow-hidden rounded-full"><span className="flex-1 bg-down/15" /><span className="flex-1 bg-up/15" /></span>
          <span className="absolute inset-y-[-4px] left-1/2 w-0.5 -translate-x-1/2 bg-foreground" />
          {moved && <span className="absolute top-1/2 size-2.5 -translate-1/2 rounded-full border-2 border-muted-foreground bg-card" style={{ left: at(published.gap) }} />}
          <span className={cn("absolute top-1/2 size-3.5 -translate-1/2 rounded-full ring-2 ring-card motion-safe:transition-[left] motion-safe:duration-700", side === "up" ? "bg-up" : side === "down" ? "bg-down" : "bg-foreground")} style={{ left: at(gap) }} />
        </div>
        <div aria-hidden className="grid grid-cols-3 text-xs text-muted-foreground tabular-nums">
          <span>올웨더</span>
          <span className="text-center">{average}일선{now && ` 약 ${num(Math.round(now.line / 10) * 10)}`}</span>
          <span className="text-right">주식</span>
        </div>
      </div>
      <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground tabular-nums">
        <LiveStamp of={index} market={market} fallback={`국내 ${close}`} />
        {moved && <span>{close}에는 <Signed value={published.gap} /></span>}
        <span>{monthDay(decides)}({weekday(decides)}) 종가로 판단</span>
      </p>
    </figure>
  )
}
