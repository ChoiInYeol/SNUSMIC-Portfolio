"use client"

import { Skeleton } from "@workspace/ui/components/skeleton"
import { cn } from "@workspace/ui/lib/utils"

import { LiveStamp } from "@/components/live/live"
import { date, direction, num, pct } from "@/lib/format"
import { localTime } from "@/lib/prices/session"
import { usePastPrices } from "@/lib/prices/use-history"
import { useQuote } from "@/lib/prices/use-quote"
import type { Market } from "@/lib/schemas"
import type { SharePage } from "@/lib/share-page"

const isOld = (at: number) => Date.now() / 1000 - at > 5 * 86_400 // halted, or no longer traded

/** The price the page is about: the latest trade, or the close known when the page was built. The space is kept while it loads. */
export function PriceNow({ ticker, market, close }: { ticker: string; market: Market; close: SharePage["close"] }) {
  const quote = useQuote(ticker), past = usePastPrices(ticker)
  const latest = quote ?? past.history
  const value = latest?.price ?? close?.price, before = latest?.previous ?? null
  const change = value != null && before ? value - before : null
  const way = direction(change), failed = past.state === "failed" || past.state === "none"
  if (value == null) {
    return failed ? <p className="text-sm text-muted-foreground">{past.state === "none" ? "시세 없음" : "시세를 불러오지 못했습니다"}</p>
      : <Skeleton className="mb-5 h-10 w-44 sm:h-12 sm:w-56" />
  }
  return (
    <div className="flex flex-col gap-1">
      <p className="flex flex-wrap items-baseline gap-x-3">
        <span className="text-4xl font-bold tracking-tight sm:text-5xl">{market === "US" ? `$${num(value, 2)}` : <>{num(value)}<span className="ms-0.5 text-2xl font-semibold sm:text-3xl">원</span></>}</span>
        {change != null && (
          <span className={cn("text-base font-semibold tabular-nums", way === "up" && "text-up", way === "down" && "text-down")}>
            {way === "up" ? "+" : way === "down" ? "-" : ""}{market === "US" ? num(Math.abs(change), 2) : num(Math.abs(change))} ({pct((change / before!) * 100, 2)})
          </span>
        )}
      </p>
      <p className="min-h-4 text-xs text-muted-foreground">
        {latest && isOld(latest.at) ? `${date(localTime(market, new Date(latest.at * 1000)).day)} 마지막 거래`
          : latest ? <LiveStamp of={ticker} market={market} />
          : close && `${date(close.day)} 종가${past.state === "failed" ? ", 지금 시세는 불러오지 못했습니다" : ""}`}
      </p>
    </div>
  )
}
