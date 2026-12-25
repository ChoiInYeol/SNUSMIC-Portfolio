"use client"

import { cn } from "@workspace/ui/lib/utils"
import { Fragment } from "react"

import { reachOf } from "@/components/charts/spread"
import { LiveStamps, Tick, useFreshQuotes } from "@/components/live/live"
import { num, pct } from "@/lib/format"
import { gapNow, leaning } from "@/lib/gap"
import { monthDay } from "@/lib/moments"
import { INSTRUMENTS } from "@/lib/prices/instruments"
import type { IndexState, Market } from "@/lib/schemas"
import { marketText } from "@/lib/sizing"

export type Level = IndexState & { /** What `gap` was measured at. */ close: number }

/**
 * Both indexes against the average that decides for the shares of their country, on one scale: the price now as a dot, and
 * the published close as a ring where that is somewhere else. What it means stands beside it.
 */
export function IndexGaps({ markets, average, held }: { markets: Level[]; average: number; held: Market[] }) {
  const quotes = useFreshQuotes(markets.map((m) => m.index))
  const rows = markets.map((m) => {
    const live = gapNow(m, quotes[m.index], m.market), now = live?.gap ?? m.gap
    const [start, by, rest] = marketText(m, now, average, held.includes(m.market))
    return { ...m, now, line: live?.line ?? m.close / (1 + m.gap / 100), side: leaning(now), moved: Math.abs(now - m.gap) >= 0.05, name: INSTRUMENTS[m.index].name, words: start + by + rest, rest: rest.trim() }
  })
  const reach = reachOf([5, ...rows.flatMap((r) => [r.gap * 1.2, r.now * 1.2])]), at = (gap: number) => 50 + (gap / reach) * 50
  const moved = rows.filter((r) => r.moved)

  return (
    <figure className="flex flex-col gap-4">
      <div role="img" aria-label={rows.map((r) => r.words).join(" ")} className="grid grid-cols-[8.5rem_minmax(0,1fr)] gap-x-4 sm:grid-cols-[11rem_minmax(0,1fr)]">
        <span className="col-start-2 flex overflow-hidden rounded-lg" style={{ gridRow: `1 / ${rows.length + 1}` }}><span className="flex-1 bg-down/12" /><span className="flex-1 bg-up/12" /></span>
        {rows.map((r, i) => {
          const look = r.side === "up" ? "bg-up" : r.side === "down" ? "bg-down" : "bg-foreground"
          return (
            <Fragment key={r.index}>
              <div className="col-start-1 flex min-h-24 flex-col justify-center gap-0.5 py-2" style={{ gridRow: i + 1 }}>
                <span className="text-xs font-medium">{r.name}</span>
                <Tick value={r.now} className={cn("text-xl leading-tight font-bold tracking-tight sm:text-2xl", r.side === "up" ? "text-up" : r.side === "down" && "text-down")}>
                  {r.side ? `${pct(Math.abs(r.now), 1, false)} ${r.now < 0 ? "낮음" : "높음"}` : "거의 같음"}
                </Tick>
                <span className="text-xs/snug text-pretty text-muted-foreground">{r.rest}</span>
              </div>
              <div className="relative col-start-2" style={{ gridRow: i + 1 }}>
                <span className={cn("absolute top-1/2 h-1.5 -translate-y-1/2 opacity-45", look)} style={r.now < 0 ? { left: `${at(r.now)}%`, right: "50%" } : { left: "50%", right: `${100 - at(r.now)}%` }} />
                {r.moved && <span className="absolute top-1/2 size-2.5 -translate-1/2 rounded-full border-2 border-muted-foreground bg-card" style={{ left: `${at(r.gap)}%` }} />}
                <span className={cn("absolute top-1/2 size-4 -translate-1/2 rounded-full ring-3 ring-card motion-safe:transition-[left] motion-safe:duration-700", look)} style={{ left: `${at(r.now)}%` }} />
              </div>
            </Fragment>
          )
        })}
        <span className="col-start-2 mx-auto w-0.5 bg-foreground" style={{ gridRow: `1 / ${rows.length + 1}` }} />
        <span className="col-start-2 mt-1.5 grid grid-cols-[1fr_auto_1fr] text-xs text-muted-foreground"><span>낮음</span><span className="font-medium text-foreground">{average}일선</span><span className="text-right">높음</span></span>
      </div>
      <figcaption className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground tabular-nums">
        <LiveStamps shares={markets.map((m) => ({ market: m.market, ticker: m.index }))} asOf={monthDay(markets[0]!.as_of)} />
        <span>{average}일선: {rows.map((r) => `${r.name} 약 ${num(Math.round(r.line / 10) * 10)}`).join(", ")}</span>
        {moved.length > 0 && <span className="inline-flex items-center gap-1.5"><span aria-hidden className="size-2 rounded-full border-2 border-muted-foreground" />{moved.map((r) => `${r.name} ${monthDay(r.as_of)} 종가`).join(", ")}</span>}
      </figcaption>
    </figure>
  )
}
