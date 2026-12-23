"use client"

import { cn } from "@workspace/ui/lib/utils"

import { Sparkline } from "@/components/charts/sparkline"
import { Tick } from "@/components/live/live"
import { useNow } from "@/components/live/use-now"
import { Signed } from "@/components/signed"
import { num } from "@/lib/format"
import { closeBefore, monthDay, stampOf } from "@/lib/moments"
import type { Quote } from "@/lib/prices/contract"
import { INSTRUMENTS } from "@/lib/prices/instruments"
import { useQuotes } from "@/lib/prices/use-quote"
import type { Close, Ideas, Market } from "@/lib/schemas"

const SHOWN = ["KOSPI", "KOSDAQ", "SP500", "NASDAQ100", "USDKRW"] as const satisfies (keyof Ideas["indices"])[]

function Cell({ of, quote, closes }: { of: (typeof SHOWN)[number]; quote: Quote | undefined; closes: readonly [Close, Close] }) {
  const { name, market } = INSTRUMENTS[of], [earlier, last] = closes
  const price = quote?.price ?? last.close
  // The won's rate trades past midnight in New York, so its day is Yahoo's to tell.
  const before = !quote ? earlier.close : of === "USDKRW" ? quote.previous : closeBefore(market, quote, closes)
  const change = before ? (price / before - 1) * 100 : null
  return (
    <div className="flex min-w-0 flex-col gap-0.5 bg-background px-1.5 py-2 min-[390px]:px-2 sm:px-3">
      <dt className="flex items-center justify-between gap-1 text-[0.7rem] whitespace-nowrap text-muted-foreground">
        {name}
        <Sparkline values={quote?.day ?? []} base={before} className={cn("h-3.5 w-8 sm:w-14", change != null && (change > 0 ? "text-up" : change < 0 ? "text-down" : ""))} />
      </dt>
      <dd className="flex h-5 items-baseline justify-between gap-1 whitespace-nowrap">
        <Tick value={price} className="text-sm font-semibold">{num(price, price >= 5000 ? 0 : 1)}</Tick>
        <Signed value={change} digits={2} className="text-xs" />
      </dd>
    </div>
  )
}

function State({ of, market, now, close }: { of: Quote | undefined; market: Market; now: Date | null; close: Close }) {
  const { live, short } = of && now ? stampOf(market, of.at, now) : { live: false, short: `${market === "KR" ? "국내" : "미국"} ${monthDay(close.day)} 종가` }
  return (
    <span className="flex h-4 items-center gap-1.5 whitespace-nowrap">
      <span aria-hidden className={cn("size-1.5 rounded-full", live ? "bg-primary motion-safe:animate-pulse" : "bg-chart-muted")} />
      {short}
    </span>
  )
}

/** The markets behind the book, in one band: the published closes, then the prices now. The last cell says which. */
export function IndexStrip({ closes }: { closes: Ideas["indices"] }) {
  const quotes = useQuotes([...SHOWN]), now = useNow()
  return (
    <section aria-label="지수와 환율" className="mb-10 border-y bg-border">
      <dl className="grid grid-cols-2 gap-px min-[360px]:grid-cols-3 lg:grid-cols-6">
        {SHOWN.map((key) => <Cell key={key} of={key} quote={quotes[key]} closes={closes[key]} />)}
        <div className="flex min-w-0 flex-col justify-center bg-background px-1.5 py-2 text-[0.7rem] text-muted-foreground min-[390px]:px-2 sm:px-3">
          <dt className="sr-only">시세 시각</dt>
          <dd className="flex flex-col">
            <State of={quotes.KOSPI ?? quotes.KOSDAQ} market="KR" now={now} close={closes.KOSPI[1]} />
            <State of={quotes.SP500 ?? quotes.NASDAQ100} market="US" now={now} close={closes.SP500[1]} />
          </dd>
        </div>
      </dl>
    </section>
  )
}
