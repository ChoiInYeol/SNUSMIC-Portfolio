"use client"

import { cn } from "@workspace/ui/lib/utils"
import { useSyncExternalStore } from "react"

import { Signed } from "@/components/signed"
import { pct, price as money } from "@/lib/format"
import type { Quote } from "@/lib/prices/contract"
import { isMoving } from "@/lib/prices/session"
import { useQuote } from "@/lib/prices/use-quote"
import type { Market } from "@/lib/schemas"

/**
 * Numbers that start as the published close, rendered on the server, and become the latest price once it arrives.
 * Without a price service they simply stay what they were. Put a <LiveStamp> near them: it says how fresh they are.
 */

const OLD = 5 * 86_400 // seconds: a last trade before this is a halted or delisted share, whose close we know better

function useFresh(ticker: string | null): Quote | undefined {
  const quote = useQuote(ticker)
  return quote && Date.now() / 1000 - quote.at < OLD ? quote : undefined
}

/** Lights up for a moment when the number changes. */
function Tick({ value, children, className }: { value: number | null; children: React.ReactNode; className?: string }) {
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
  const now = quote?.price ?? close, room = (1 - stop / now) * 100
  return <Tick value={room} className={cn(room <= 0 && "font-semibold text-down", className)}>{room <= 0 ? "손절가 이탈" : pct(-room)}</Tick>
}

const never = () => () => {}

/** When the prices nearby were traded: "실시간 14:32", or the session they closed at. Give it one share of each market shown. */
export function LiveStamp({ of, market, className }: { of: string; market: Market; className?: string }) {
  const quote = useFresh(of)
  const mounted = useSyncExternalStore(never, () => true, () => false)
  if (!quote || !mounted) return null
  const open = isMoving(market)
  const time = new Date(quote.at * 1000).toLocaleString("ko-KR", { month: "numeric", day: "numeric", hour: "2-digit", minute: "2-digit", hourCycle: "h23", timeZone: "Asia/Seoul" })
  return (
    <span className={cn("inline-flex items-center gap-1.5 text-xs text-muted-foreground tabular-nums", className)}>
      {open && <span aria-hidden className="size-1.5 rounded-full bg-primary motion-safe:animate-pulse" />}
      {market === "US" ? "미국" : "국내"} {time} {open ? (market === "KR" ? "시세 (20분 지연)" : "시세") : "종가"}
    </span>
  )
}
