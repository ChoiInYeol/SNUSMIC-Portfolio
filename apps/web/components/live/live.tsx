"use client"

import { cn } from "@workspace/ui/lib/utils"
import { useMemo } from "react"

import { useNow } from "@/components/live/use-now"
import { Signed } from "@/components/signed"
import { NEAR, roomTo } from "@/lib/book"
import { pct, price as money } from "@/lib/format"
import { stampOf } from "@/lib/moments"
import type { Quote } from "@/lib/prices/contract"
import { useQuote, useQuotes } from "@/lib/prices/use-quote"
import type { Market } from "@/lib/schemas"

/**
 * Numbers that start as the published close, rendered on the server, and become the latest price once it arrives.
 * Without a price service they simply stay what they were. Put a <LiveStamp> near them: it says how fresh they are.
 */

const OLD = 5 * 86_400 // seconds: a last trade before this is a halted or delisted share, whose close we know better

const fresh = (quote: Quote) => Date.now() / 1000 - quote.at < OLD

export function useFresh(ticker: string | null): Quote | undefined {
  const quote = useQuote(ticker)
  return quote && fresh(quote) ? quote : undefined
}

/** The prices of many shares, for a sum or a ranking. Empty until the first arrive. */
export function useFreshQuotes(keys: string[]): Record<string, Quote> {
  const quotes = useQuotes(keys)
  return useMemo(() => Object.fromEntries(Object.entries(quotes).filter(([, quote]) => fresh(quote))), [quotes])
}

/** Lights up for a moment when the number changes. */
export function Tick({ value, children, className }: { value: number | null; children: React.ReactNode; className?: string }) {
  return <span key={value} className={cn("rounded-xs tabular-nums motion-safe:animate-in motion-safe:duration-700 motion-safe:fade-in-40", className)}>{children}</span>
}

export function LivePrice({ ticker, market, close, className }: { ticker: string; market: Market; close: number | null; className?: string }) {
  const quote = useFresh(ticker)
  const value = quote?.price ?? close
  return <Tick value={value} className={className}>{money(value, market)}</Tick>
}

/** The change since the last close. `fallback` is what the page knew when it was built. */
export function LiveDayChange({ ticker, fallback = null, className }: { ticker: string; fallback?: number | null; className?: string }) {
  const quote = useFresh(ticker)
  const value = quote?.previous ? (quote.price / quote.previous - 1) * 100 : fallback
  return <Tick value={value}><Signed value={value} className={className} /></Tick>
}

/** The return since a price paid. `fallback` is the return at the published close. */
export function LiveReturn({ ticker, entry, fallback, className }: { ticker: string; entry: number; fallback: number | null; className?: string }) {
  const quote = useFresh(ticker)
  const value = quote ? (quote.price / entry - 1) * 100 : fallback
  return <Tick value={value}><Signed value={value} className={className} /></Tick>
}

/** How far the price may still fall before the stop, in % of the price. At or below it the text says so. */
export function LiveToStop({ ticker, stop, close, className }: { ticker: string; stop: number; close: number; className?: string }) {
  const quote = useFresh(ticker)
  const room = roomTo(stop, quote?.price ?? close)
  return <Tick value={room} className={cn(room <= 0 && "font-semibold text-down", className)}>{room <= 0 ? "손절가 이탈" : pct(-room)}</Tick>
}

const WIDE = 40 // % of the price: a bar this long or longer is full

/** The same, with a bar as long as the room: a short one is close to being sold. */
export function LiveStopScale({ ticker, stop, close, className }: { ticker: string; stop: number; close: number; className?: string }) {
  const quote = useFresh(ticker)
  const room = roomTo(stop, quote?.price ?? close)
  return (
    <span className={cn("inline-flex items-center gap-2", className)}>
      <span aria-hidden className="h-1.5 w-16 shrink-0 overflow-hidden rounded-full bg-muted">
        <span className={cn("block h-full rounded-full motion-safe:transition-[width]", room <= NEAR ? "bg-down" : "bg-foreground/35")} style={{ width: `${Math.min(Math.max(room / WIDE, 0.04), 1) * 100}%` }} />
      </span>
      <LiveToStop ticker={ticker} stop={stop} close={close} className="w-16 text-right" />
    </span>
  )
}

/** One stamp for each market among the shares shown, taken from the latest trade: a single halted share says nothing about the rest. */
export function LiveStamps({ shares, asOf, className }: { shares: { market: Market; ticker: string }[]; /** The published close, as "12.23". */ asOf: string; className?: string }) {
  const quotes = useFreshQuotes(shares.map((s) => s.ticker)), now = useNow()
  const stamps = (["KR", "US"] as const).flatMap((market) => {
    const at = Math.max(0, ...shares.map((s) => (s.market === market && quotes[s.ticker]?.at) || 0))
    return at && now ? [{ market, ...stampOf(market, at, now) }] : []
  })
  return (
    <span className={cn("flex flex-wrap gap-x-3 gap-y-0.5 text-xs text-muted-foreground tabular-nums", className)}>
      {stamps.length ? stamps.map((s) => <Stamp key={s.market} {...s} />) : `${asOf} 종가`}
    </span>
  )
}

const Stamp = ({ live, text }: { live: boolean; text: string }) => (
  <span className="inline-flex items-center gap-1.5">{live && <span aria-hidden className="size-1.5 rounded-full bg-primary motion-safe:animate-pulse" />}{text}</span>
)

/**
 * What the prices nearby are: "국내 14:12, 20분 지연" from a running session, else the session they closed. Give it one
 * share of each market shown. `fallback` stands there until a price arrives, and for good when none does.
 */
export function LiveStamp({ of, market, fallback = null, className }: { of: string; market: Market; fallback?: React.ReactNode; className?: string }) {
  const quote = useFresh(of), now = useNow()
  const stamp = quote && now ? stampOf(market, quote.at, now) : null
  if (!stamp && fallback === null) return null
  return <span className={cn("text-xs text-muted-foreground tabular-nums", className)}>{stamp ? <Stamp {...stamp} /> : fallback}</span>
}
