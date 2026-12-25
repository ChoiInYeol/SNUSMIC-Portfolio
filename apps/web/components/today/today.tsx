"use client"

import { IconAlertTriangle, IconCalendarEvent, IconInfoCircle } from "@tabler/icons-react"
import { cn } from "@workspace/ui/lib/utils"
import Link from "next/link"

import { LiveStamps, Tick, useFreshQuotes } from "@/components/live/live"
import { Stages } from "@/components/live/stages"
import { Signed } from "@/components/signed"
import { bookNow, type Holding } from "@/lib/book"
import { date } from "@/lib/format"
import { gapNow, leaning } from "@/lib/gap"
import { ageOf, dayWord, endedAt, isOver, lateAt, lateText, monthDay, opensText, weekday } from "@/lib/moments"
import { closing } from "@/lib/prices/session"
import type { Ideas } from "@/lib/schemas"
import { holdsShares, holdsText, isNews, isQuiet, marketText, missingText, STRATEGY } from "@/lib/sizing"

const LINK = "tap-area font-medium text-primary underline-offset-4 hover:underline"

/**
 * What to do today, largest; beside it what the strategy holds, how that is doing and when it decides again; below, why.
 * The decision is the last evening's and stays; only what is measured against it moves.
 */
export function Today({ decision, trend: { average, markets, parts, next: decides }, holdings, asOf, next, usdkrw }: Pick<Ideas, "decision" | "trend" | "usdkrw"> & {
  holdings: (Holding & { rs: number | null })[]
  asOf: string
  /** The Korean session after `asOf`: its open is the one to trade at, its evening brings the next update. */
  next: string
}) {
  const quotes = useFreshQuotes([...holdings.map((h) => h.ticker), ...markets.map((m) => m.index), "USDKRW"])
  const trades = decision.filter((line) => !isQuiet(line)), missing = missingText(decides, asOf), deciding = parts.filter((p) => p.next === next).length, moved = bookNow(holdings, quotes, usdkrw)?.today

  function todo(at: Date, now: Date | null) {
    const age = ageOf(next, at), due = trades.length > 0 && !isOver("KR", next, at), opens = opensText(markets, now)
    if (age === "ended") {
      return (
        <>
          <Headline label={`${STRATEGY.name} 전략, 마지막 보유`} title={holdsText(holdings)} />
          <p className="text-sm/relaxed text-muted-foreground">{date(asOf)} 종가까지의 기록입니다. 그 뒤로는 새 판단이 없으니 매매에 쓰지 마세요.</p>
          <p className="text-sm"><Link href="/strategy" className={LINK}>전략 성과 보기</Link></p>
        </>
      )
    }
    return (
      <>
        <div className="flex flex-wrap items-end justify-between gap-x-12 gap-y-5">
          <Headline label={`${STRATEGY.name} 전략, 오늘 할 일`} title={due ? "매매 있음" : age === "late" ? "갱신 지연" : "매매 없음"} />
          <dl className="grid grid-cols-2 gap-x-6 gap-y-3 max-sm:w-full sm:flex sm:gap-x-10">
            <Fact label="보유" className="max-sm:col-span-2" hint={holdings.some((h) => h.rs === null) ? "올웨더는 미국 주식, 채권, 금, 원자재 ETF" : null}>{holdsText(holdings)}</Fact>
            <Fact label="보유 종목의 하루 수익률" hint="원화 기준"><Tick value={moved ?? null}><Signed value={moved} digits={2} /></Tick></Fact>
            <Fact label="다음 판단일" hint="종목을 다시 고르는 날">{missing ? "자료 대기 중" : `${monthDay(decides)}(${weekday(decides)})`}</Fact>
          </dl>
        </div>
        {due && (
          <div className="flex flex-col gap-0.5 rounded-xl bg-highlight px-4 py-3 text-sm/relaxed text-highlight-foreground">
            {trades.map((line) => <p key={line}>{line}</p>)}
            {opens && <p>{opens}에 시가로 사고팝니다.</p>}
          </div>
        )}
        {decision.filter(isNews).map((line) => <Notice key={line} icon={<IconInfoCircle aria-hidden />}>{line}</Notice>)}
        {missing && <Notice icon={<IconAlertTriangle aria-hidden />}>{missing}</Notice>}
        {age === "late" && <Notice icon={<IconAlertTriangle aria-hidden />}>{lateText(next, asOf)}</Notice>}
        {deciding > 0 && age === "fresh" && (
          <Notice icon={<IconCalendarEvent aria-hidden />}>{dayWord(next, now)} 종가로 자금의 {parts.length}분의 {deciding}을 다시 판단합니다. 결과는 저녁 7시쯤 여기에 나옵니다.</Notice>
        )}
        <ul className="flex flex-col gap-0.5 text-sm/relaxed text-pretty">
          {markets.map((m) => {
            const gap = gapNow(m, quotes[m.index], m.market)?.gap ?? m.gap, side = leaning(gap)
            const [start, by, rest] = marketText(m, gap, average, holdsShares(holdings, m.market))
            return <li key={m.index}>{start}<Tick value={gap} className={cn("font-semibold", side === "up" ? "text-up" : side === "down" && "text-down")}>{by}</Tick>{rest}</li>
          })}
        </ul>
        <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1.5 text-xs text-muted-foreground tabular-nums">
          <span className="flex flex-wrap gap-x-4 gap-y-0.5">
            <span>{monthDay(asOf)} 종가 기준입니다. 평일 저녁 7시쯤 갱신합니다.</span>
            <span className="flex gap-x-1">시세:<LiveStamps shares={markets.map((m) => ({ market: m.market, ticker: m.index }))} asOf={monthDay(asOf)} /></span>
          </span>
          <Link href="/strategy#orders" className={cn(LINK, "text-sm")}>보유 종목과 수량 보기</Link>
        </div>
      </>
    )
  }

  return <Stages turns={[...(trades.length ? [closing("KR", next)] : []), lateAt(next), endedAt(next)]} className="mb-6 flex flex-col gap-4">{todo}</Stages>
}

const Headline = ({ label, title }: { label: string; title: string }) => (
  <h1 className="flex flex-col gap-1">
    <span className="text-sm font-medium text-muted-foreground">{label}</span>
    <span className="text-4xl font-bold tracking-tight sm:text-5xl">{title}</span>
  </h1>
)

const Fact = ({ label, hint, className, children }: { label: string; hint: string | null; className?: string; children: React.ReactNode }) => (
  <div className={cn("flex flex-col gap-0.5", className)}>
    <dt className="text-xs text-muted-foreground">{label}</dt>
    <dd className="text-lg/7 font-semibold tabular-nums">{children}</dd>
    {hint && <dd className="text-xs text-muted-foreground">{hint}</dd>}
  </div>
)

export const Notice = ({ icon, children }: { icon: React.ReactNode; children: React.ReactNode }) => (
  <p className="flex gap-2 text-sm/relaxed [&_svg]:mt-0.5 [&_svg]:size-4 [&_svg]:shrink-0">{icon}<span>{children}</span></p>
)
