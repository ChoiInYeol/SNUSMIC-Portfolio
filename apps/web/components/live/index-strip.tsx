"use client"

import { Skeleton } from "@workspace/ui/components/skeleton"
import { cn } from "@workspace/ui/lib/utils"

import { Sparkline } from "@/components/charts/sparkline"
import { Tick } from "@/components/live/live"
import { useLate, useNow } from "@/components/live/use-now"
import { Signed } from "@/components/signed"
import { num } from "@/lib/format"
import { stampOf } from "@/lib/moments"
import type { Quote } from "@/lib/prices/contract"
import { INSTRUMENTS, type InstrumentKey } from "@/lib/prices/instruments"
import { useQuotes } from "@/lib/prices/use-quote"
import type { Market } from "@/lib/schemas"

const SHOWN = ["KOSPI", "KOSDAQ", "SP500", "NASDAQ100", "USDKRW"] as const satisfies InstrumentKey[]
const PATIENCE = 7_000 // ms: longer than the price service itself waits

function Cell({ name, quote, late }: { name: string; quote: Quote | undefined; late: boolean }) {
  const change = quote?.previous ? (quote.price / quote.previous - 1) * 100 : null
  return (
    <div className="flex min-w-0 flex-col gap-0.5 bg-background px-1.5 py-2 min-[390px]:px-2 sm:px-3">
      <dt className="flex items-center justify-between gap-1 text-[0.7rem] whitespace-nowrap text-muted-foreground">
        {name}
        <Sparkline values={quote?.day ?? []} base={quote?.previous} className={cn("h-3.5 w-8 sm:w-14", change != null && (change > 0 ? "text-up" : change < 0 ? "text-down" : ""))} />
      </dt>
      <dd className="flex h-5 items-baseline justify-between gap-1 whitespace-nowrap">
        {quote ? (
          <>
            <Tick value={quote.price} className="text-sm font-semibold">{num(quote.price, quote.price >= 5000 ? 0 : 1)}</Tick>
            <Signed value={change} digits={2} className="text-xs" />
          </>
        ) : late ? <span className="text-sm text-muted-foreground">-</span> : <Skeleton className="h-3.5 w-full self-center" />}
      </dd>
    </div>
  )
}

function State({ of, market, now }: { of: Quote | undefined; market: Market; now: Date | null }) {
  const stamp = of && now ? stampOf(market, of.at, now) : null
  return (
    <span className="flex h-4 items-center gap-1.5 whitespace-nowrap">
      {stamp && <span aria-hidden className={cn("size-1.5 rounded-full", stamp.live ? "bg-primary motion-safe:animate-pulse" : "bg-chart-muted")} />}
      {stamp?.short}
    </span>
  )
}

/** The markets behind the book, in one band. The last cell says what the values are: running, late, or a close. */
export function IndexStrip({ asOf }: { /** The published closes, as "12.23": what the page shows without prices. */ asOf: string }) {
  const quotes = useQuotes([...SHOWN]), now = useNow(), late = useLate(PATIENCE)
  const none = SHOWN.every((key) => !quotes[key])
  return (
    <section aria-label="지수와 환율" className="mb-10 border-y bg-border">
      {none && late ? (
        <p className="flex min-h-[9.9rem] items-center bg-background text-xs text-muted-foreground min-[360px]:min-h-[6.6rem] lg:min-h-[3.3rem]">지금 시세를 불러오지 못해 {asOf} 종가로 보여 줍니다.</p>
      ) : (
        <dl className="grid grid-cols-2 gap-px min-[360px]:grid-cols-3 lg:grid-cols-6">
          {SHOWN.map((key) => <Cell key={key} name={INSTRUMENTS[key].name} quote={quotes[key]} late={late} />)}
          <div className="flex min-w-0 flex-col justify-center bg-background px-1.5 py-2 text-[0.7rem] text-muted-foreground min-[390px]:px-2 sm:px-3">
            <dt className="sr-only">시세 시각</dt>
            <dd className="flex flex-col"><State of={quotes.KOSPI ?? quotes.KOSDAQ} market="KR" now={now} /><State of={quotes.SP500 ?? quotes.NASDAQ100} market="US" now={now} /></dd>
          </div>
        </dl>
      )}
    </section>
  )
}
