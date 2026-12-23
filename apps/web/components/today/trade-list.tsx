"use client"

import { cn } from "@workspace/ui/lib/utils"

import { LiveDayChange, LivePrice } from "@/components/live/live"
import { Stages } from "@/components/live/stages"
import { StockName } from "@/components/stock/stock-name"
import { pct } from "@/lib/format"
import type { Pending } from "@/lib/holdings"
import { isOver, openingText } from "@/lib/moments"
import { closing } from "@/lib/prices/session"

export const SIDE = { buy: "매수", sell: "매도" } as const

export const isPast = (t: Pending, at: Date) => isOver(t.market, t.day, at)
/** When the page has to say something else: as each trade's session ends. */
export const turnsOf = (pending: Pending[]) => pending.map((t) => closing(t.market, t.day))

/** Trades still to be made, at which open, and how the shares stand now. */
export function TradeList({ due, now, className }: { due: Pending[]; now: Date | null; className?: string }) {
  if (!due.length) return null
  return (
    <ul className={cn("flex flex-col divide-y border-y", className)} aria-label="다음 매매">
      {due.map((t) => (
        <li key={`${t.side}-${t.ticker}`} className="flex items-center justify-between gap-3 py-2.5 text-sm">
          <span className="flex min-w-0 flex-col gap-0.5">
            <span className="flex min-w-0 items-baseline gap-2">
              <span className={cn("shrink-0 font-semibold", t.side === "buy" ? "text-up" : "text-down")}>{SIDE[t.side]}</span>
              <span className="truncate font-semibold"><StockName name={t.name} ticker={t.ticker} /></span>
            </span>
            <span className="text-xs text-muted-foreground tabular-nums">{openingText(t.market, t.day, now)}{t.side === "buy" ? `, 투자금의 ${pct(t.weight_pct, 0, false)}` : `, ${t.note}`}</span>
          </span>
          <span className="flex shrink-0 flex-col items-end gap-0.5">
            <LivePrice ticker={t.ticker} market={t.market} close={t.price} className="font-medium" />
            <LiveDayChange ticker={t.ticker} className="text-xs" />
          </span>
        </li>
      ))}
    </ul>
  )
}

/** The same, on its own on a page: nothing once they are made. */
export function NextTrades({ pending }: { pending: Pending[] }) {
  if (!pending.length) return null
  return <Stages turns={turnsOf(pending)} className="empty:hidden">{(at, now) => <TradeList due={pending.filter((t) => !isPast(t, at))} now={now} className="rounded-xl border bg-card px-4" />}</Stages>
}
