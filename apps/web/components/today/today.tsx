"use client"

import { IconAlertTriangle, IconCalendarEvent, IconInfoCircle } from "@tabler/icons-react"
import { cn } from "@workspace/ui/lib/utils"
import Link from "next/link"

import { LiveDayChange, LivePrice, LiveStamps, Tick, useFreshQuotes } from "@/components/live/live"
import { Stages } from "@/components/live/stages"
import { Signed } from "@/components/signed"
import { StockName } from "@/components/stock/stock-name"
import { bookNow, type Holding } from "@/lib/book"
import type { FollowedStrategy } from "@/lib/data"
import { date, pct } from "@/lib/format"
import { gapNow, leaning } from "@/lib/gap"
import { dayText, dayWord, eveningOf, monthDay } from "@/lib/moments"
import { sessionAfter } from "@/lib/prices/session"
import type { Earned } from "@/lib/schemas"
import { fundOf, sinceText } from "@/lib/signals"
import { holdsShares, holdsText, weightText } from "@/lib/sizing"
import { strategyPath } from "@/lib/strategies"
import { dueOf, marketText, phaseOf, turnsOf, warningOf } from "@/lib/todo"

import { Notice, Trades } from "./trades"

const LINK = "tap-area font-medium text-primary underline-offset-4 hover:underline"
const FEW = 5 // so many shares are named one by one

export type Evening = Pick<FollowedStrategy, "key" | "name" | "market" | "as_of" | "next" | "trades" | "news" | "trend"> & {
  slipped: string | null; holdings: (Holding & { name: string; rs: number | null })[]; signal: Earned | null; /** The close of its first published decision. */ published: string
}

/** What each strategy asks for today, one beside the other in the same order, so that nothing is overlooked. */
export function Today({ strategies, usdkrw }: { strategies: Evening[]; usdkrw: number }) {
  return (
    <section aria-labelledby="today" className="mb-12 flex flex-col gap-4">
      <header className="flex flex-col gap-1">
        <h1 id="today" className="text-3xl font-bold tracking-tight sm:text-4xl">오늘 할 일</h1>
        <p className="max-w-3xl text-sm/relaxed text-pretty text-muted-foreground">서로 다른 두 전략이 지금 사고파는 종목입니다. 둘은 따로 움직이니 하나만 골라 따라도 됩니다. 평일 저녁 7시쯤 갱신합니다.</p>
      </header>
      <div className="grid gap-4 lg:grid-cols-2">
        {strategies.map((s) => <article key={s.key} aria-label={`${s.name} 전략`} className="min-w-0 rounded-xl border bg-card"><Card strategy={s} usdkrw={usdkrw} /></article>)}
      </div>
    </section>
  )
}

/** The decision is the last evening's and stays; only what is measured against it moves. */
function Card({ strategy, usdkrw }: { strategy: Evening; usdkrw: number }) {
  const { key, name, market, as_of, next, trades, news, trend, slipped, holdings, signal, published } = strategy, evening = eveningOf(market, next)
  const quotes = useFreshQuotes([...holdings.map((h) => h.ticker), ...(trend?.markets.map((m) => m.index) ?? []), "USDKRW"]), moved = bookNow(holdings, quotes, usdkrw)?.today
  const deciding = next !== sessionAfter(market, as_of) ? 0 : trend ? trend.parts.filter((p) => p.next === next).length : 1

  return (
    <Stages turns={turnsOf(strategy)} className="flex h-full flex-col gap-4 p-4 sm:p-5">{(at, now) => {
      const phase = phaseOf(strategy, at), due = dueOf(trades, at).length > 0, warning = warningOf(strategy, phase), coming = phase !== "lacking" && phase !== "overdue"
      if (phase === "ended") {
        return (
          <>
            <Head href={strategyPath(key)} name={name} state="갱신 끝남" />
            <p className="text-sm font-medium">마지막 보유: {holdsText(holdings)}</p>
            <p className="text-sm/relaxed text-muted-foreground">{date(as_of)} 종가까지의 기록입니다. 그 뒤로는 갱신하지 않으니 매매에 쓰지 마세요.</p>
          </>
        )
      }
      return (
        <>
          <Head href={strategyPath(key)} name={name} state={due ? "매매 있음" : phase === "overdue" ? "갱신 지연" : "매매 없음"} strong={due} />
          <Trades trades={trades} at={at} now={now} />
          {warning && <Notice icon={<IconAlertTriangle aria-hidden />}>{warning}</Notice>}
          {holdings.length <= FEW && holdings.every((h) => h.rs !== null) ? (
            <ul aria-label={due ? "매매 후 보유할 종목" : "보유 종목"} className="divide-y border-y text-sm">
              {holdings.map((h) => (
                <li key={h.ticker} className="grid grid-cols-[minmax(0,1fr)_auto_3.5rem] items-baseline gap-x-3 py-2">
                  <span className="truncate font-medium"><StockName name={h.name} ticker={h.ticker} /></span>
                  <span className="flex items-baseline gap-2"><LivePrice ticker={h.ticker} market={h.market} close={h.price} className="text-muted-foreground" /><LiveDayChange ticker={h.ticker} /></span>
                  <span className="text-right font-semibold tabular-nums">{weightText(Math.round(h.weight_pct))}</span>
                </li>
              ))}
            </ul>
          ) : <p className="text-lg/7 font-semibold tabular-nums">{holdsText(holdings)}{holdings.some((h) => h.rs === null) && <span className="block text-xs/relaxed font-normal text-muted-foreground">올웨더는 미국 주식, 채권, 금, 원자재 ETF에 나눠 담는 방법입니다.</span>}</p>}
          <dl className="grid grid-cols-2 gap-x-6 gap-y-3">
            <Fact label="하루 수익률" hint={due ? "매매 후 보유할 종목 전체, 원화 기준" : "보유 종목 전체, 원화 기준"}><Tick value={moved ?? null}><Signed value={moved} digits={2} /></Tick></Fact>
            <Fact label="다음 리밸런싱일" hint={coming ? `${dayWord(evening, now)} 저녁에 결과가 나옵니다` : null}>{coming ? dayText(next) : phase === "lacking" ? "자료 대기 중" : "결과 지연"}</Fact>
            {signal && <Returned signal={signal} since={sinceText(signal, as_of, published)} />}
          </dl>
          {trend && (
            <ul className="flex flex-col gap-0.5 text-sm/relaxed text-pretty">
              {trend.markets.map((m) => {
                const gap = gapNow(m, quotes[m.index], m.market)?.gap ?? m.gap, side = leaning(gap)
                const [start, by, rest] = marketText(m, gap, trend.average, holdsShares(holdings, m.market))
                return <li key={m.index}>{start}<Tick value={gap} className={cn("font-semibold", side === "up" ? "text-up" : side === "down" && "text-down")}>{by}</Tick>{rest}</li>
              })}
            </ul>
          )}
          {slipped && <Notice icon={<IconAlertTriangle aria-hidden />}>{slipped}</Notice>}
          {news && <Notice icon={<IconInfoCircle aria-hidden />}>{news}</Notice>}
          {deciding > 0 && coming && (
            <Notice icon={<IconCalendarEvent aria-hidden />}>{dayWord(evening, now)} 저녁에 {trend ? `자금의 ${trend.parts.length}분의 ${deciding}을` : "이번 주 순위로"} 리밸런싱한 결과가 나옵니다.</Notice>
          )}
          <footer className="mt-auto flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1.5 pt-1">
            <span className="flex flex-wrap gap-x-3 text-xs text-muted-foreground tabular-nums">
              <span>전략 기준: {monthDay(as_of)} 종가</span>
              <span className="flex gap-x-1">시세: <LiveStamps shares={trend ? trend.markets.map((m) => ({ market: m.market, ticker: m.index })) : holdings} asOf={monthDay(as_of)} /></span>
            </span>
            <span className="flex flex-wrap gap-x-4 gap-y-1.5 text-sm">
              {signal && <Link href={`${strategyPath(key)}#returns`} className={LINK}>편입 종목 수익률</Link>}
              <Link href={`${strategyPath(key)}#orders`} className={LINK}>몇 주씩 살지 계산하기</Link>
            </span>
          </footer>
        </>
      )
    }}</Stages>
  )
}

/** What the strategy has made since the first of what it holds now came in, beside the index funds: up to the last close, as the evening counted it. */
function Returned({ signal, since }: { signal: Earned; since: string }) {
  const [index, other] = signal.indexes
  return (
    <>
      <Fact label="누적 수익률" hint={since}><Signed value={signal.return_pct} /></Fact>
      <Fact label={`벤치마크(${fundOf(index!.key)})`} hint={`${fundOf(other!.key)} ${pct(other!.return_pct)}`}><Signed value={index!.return_pct} /></Fact>
    </>
  )
}

const Head = ({ href, name, state, strong = false }: { href: `/strategy/${string}`; name: string; state: string; strong?: boolean }) => (
  <header className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
    <h2 className="text-base font-semibold tracking-tight"><Link href={href} className="tap-area underline-offset-4 hover:underline">{name}</Link></h2>
    <p className={cn("text-2xl font-bold tracking-tight", !strong && "text-muted-foreground")}>{state}</p>
  </header>
)

const Fact = ({ label, hint, children }: { label: string; hint: string | null; children: React.ReactNode }) => (
  <div className="flex flex-col gap-0.5">
    <dt className="text-xs text-muted-foreground">{label}</dt>
    <dd className="text-lg/7 font-semibold tabular-nums">{children}</dd>
    {hint && <dd className="text-xs/snug text-pretty text-muted-foreground">{hint}</dd>}
  </div>
)
