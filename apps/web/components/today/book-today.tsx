"use client"

import Link from "next/link"

import { LiveStamps, LiveStopScale, Tick, useFreshQuotes } from "@/components/live/live"
import { Signed } from "@/components/signed"
import { StockName } from "@/components/stock/stock-name"
import { bookNow, roomTo } from "@/lib/book"
import { krw, num, pct } from "@/lib/format"
import type { HeldShare } from "@/lib/holdings"

const SHOWN = 3

function Column({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section aria-label={title} className="flex min-w-0 flex-col gap-1 bg-card px-4 py-3 sm:px-5">
      <h4 className="text-xs text-muted-foreground">{title}</h4>
      <ul className="flex flex-col">{children}</ul>
    </section>
  )
}

function Fact({ label, detail, children }: { label: string; detail: string; children: React.ReactNode }) {
  return (
    <dl className="flex flex-col gap-1">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="text-xl leading-none font-semibold tracking-tight tabular-nums">{children}</dd>
      <dd className="text-xs text-muted-foreground tabular-nums">{detail}</dd>
    </dl>
  )
}

/** One line of a share and a number. */
function Line({ share, children }: { share: HeldShare; children: React.ReactNode }) {
  return (
    <li className="flex items-baseline justify-between gap-3 py-1.5 text-sm">
      <span className="min-w-0 truncate font-medium"><StockName name={share.name} ticker={share.ticker} /></span>
      <span className="shrink-0">{children}</span>
    </li>
  )
}

/** The model book since the close before: its change in won, what moved it, and what is close to being sold. */
export function BookToday({ name, rule, held, nav, today, total, parked, since, asOf, usdkrw }: {
  name: string
  rule: string
  held: HeldShare[]
  nav: number
  /** The change of the published day, shown until there are prices. */
  today: number | null
  total: number
  /** Money not in shares, when there is any to speak of: "4자산 균등 지수 23%". Its value stays that of the close. */
  parked: string | null
  since: string
  asOf: string
  usdkrw: number
}) {
  const quotes = useFreshQuotes([...held.map((h) => h.ticker), "USDKRW"])
  const now = bookNow(held, nav, quotes, usdkrw), change = now?.today ?? today, value = now?.value ?? nav, sum = ((1 + total / 100) * value / nav - 1) * 100
  const moved = held.flatMap((h) => { const q = quotes[h.ticker]; return q?.previous ? [{ ...h, by: (q.price / q.previous - 1) * 100 }] : [] }).sort((a, b) => b.by - a.by)
  // Without prices the day is unknown; what is known then is how each share has done since it was bought.
  const ranked = moved.length ? moved : held.map((h) => ({ ...h, by: h.return_pct })).sort((a, b) => b.by - a.by)
  const best = ranked.slice(0, SHOWN), worst = ranked.slice(-SHOWN).reverse()
  const closest = held.flatMap((h) => (h.stop == null || h.leaving ? [] : [{ ...h, stop: h.stop, room: roomTo(h.stop, quotes[h.ticker]?.price ?? h.price) }])).sort((a, b) => a.room - b.room).slice(0, SHOWN)

  return (
    <article id="book" className="scroll-mt-16 overflow-hidden rounded-xl border bg-card" aria-labelledby="book-title">
      <header className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 border-b px-4 py-3 sm:px-5">
        <h3 id="book-title" className="text-base font-semibold tracking-tight">{name}</h3>
        <Link href="/portfolio" className="tap-area text-xs text-muted-foreground underline-offset-4 hover:underline">{num(held.length)}종목 모두 보기</Link>
      </header>
      <div className="grid grid-cols-2 items-end gap-x-4 gap-y-4 py-4 *:px-4 sm:py-5 sm:*:px-5 md:grid-cols-3">
        <div className="col-span-2 flex flex-col gap-1.5 md:col-span-1">
          <span className="text-xs text-muted-foreground">하루 변동, 원화 기준</span>
          <Tick value={change} className="text-4xl leading-none font-bold tracking-tight"><Signed value={change} digits={2} /></Tick>
          <LiveStamps shares={held} asOf={asOf} />
        </div>
        <Fact label="평가액" detail={now ? `오른 종목 ${now.up}, 내린 종목 ${now.down}` : `${asOf} 종가`}><Tick value={value}>{krw(value)}</Tick></Fact>
        <Fact label="누적 수익률" detail={`${since}년부터, 백테스트`}><Tick value={sum}><Signed value={sum} /></Tick></Fact>
      </div>
      <div className="grid gap-px border-t bg-border md:grid-cols-3">
        <Column title={moved.length ? "하루 상승률 상위" : "수익률 상위"}>{best.map((h) => <Line key={h.ticker} share={h}><Signed value={h.by} className="font-semibold" /></Line>)}</Column>
        <Column title={moved.length ? "하루 상승률 하위" : "수익률 하위"}>{worst.map((h) => <Line key={h.ticker} share={h}><Signed value={h.by} className="font-semibold" /></Line>)}</Column>
        <Column title="손절가에 가까운 종목">{closest.map((h) => <Line key={h.ticker} share={h}><LiveStopScale ticker={h.ticker} stop={h.stop} close={h.price} className="text-xs font-medium" /></Line>)}</Column>
      </div>
      <p className="border-t px-4 py-3 text-xs/relaxed break-keep text-muted-foreground sm:px-5">{rule}{parked && ` ${parked}는 종가 그대로 계산합니다.`}</p>
    </article>
  )
}
