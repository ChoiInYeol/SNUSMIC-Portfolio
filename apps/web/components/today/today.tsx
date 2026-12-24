"use client"

import { IconAlertTriangle, IconCalendarEvent } from "@tabler/icons-react"
import Link from "next/link"

import { Tick, useFreshQuotes } from "@/components/live/live"
import { Stages } from "@/components/live/stages"
import { Signed } from "@/components/signed"
import { bookNow, type Holding } from "@/lib/book"
import { date } from "@/lib/format"
import { gapNow, leaning } from "@/lib/gap"
import { ageOf, dayWord, endedAt, isOver, lateAt, monthDay, weekday } from "@/lib/moments"
import { closing } from "@/lib/prices/session"
import type { Ideas } from "@/lib/schemas"
import { holdsText, isQuiet, STRATEGY } from "@/lib/sizing"

const LINK = "tap-area font-medium text-primary underline-offset-4 hover:underline"

/**
 * What to do today, largest; beside it what the strategy holds, how that is doing and when it decides again. The decision
 * is the last evening's and stays; only what is measured against it moves.
 */
export function Today({ decision, trend, holdings, asOf, next, usdkrw }: Pick<Ideas, "decision" | "trend" | "usdkrw"> & {
  holdings: Holding[]
  asOf: string
  /** The Korean session after `asOf`: its open is the one to trade at, its evening brings the next update. */
  next: string
}) {
  const quotes = useFreshQuotes([...holdings.map((h) => h.ticker), "KOSPI", "USDKRW"])
  const switched = decision.filter((line) => !isQuiet(line)), deciding = trend.parts.filter((p) => p.next === next).length
  const gap = gapNow(trend, quotes.KOSPI, "KR")?.gap ?? trend.gap, side = leaning(gap), moved = bookNow(holdings, quotes, usdkrw)?.today

  function todo(at: Date, now: Date | null) {
    const age = ageOf(next, at), switching = switched.length > 0 && !isOver("KR", next, at)
    if (age === "ended") {
      return (
        <>
          <Headline label={STRATEGY.name} title={holdsText(trend.parts)} />
          <p className="text-sm/relaxed text-muted-foreground">{date(asOf)} 종가까지의 기록입니다. 그 뒤로는 새 판단이 없으니 매매 안내로 쓰지 마세요.</p>
          <p className="text-sm"><Link href="/strategy" className={LINK}>전략 성과</Link></p>
        </>
      )
    }
    return (
      <>
        <div className="flex flex-wrap items-end justify-between gap-x-12 gap-y-4">
          <Headline label="오늘 할 일" title={switching ? "종목 교체" : age === "late" ? "갱신 지연" : "매매 없음"} />
          <dl className="grid grid-flow-col justify-between gap-x-4 max-sm:w-full sm:gap-x-10">
            <Fact label="보유">{trend.parts.every((p) => p.up === trend.up) ? holdsText(trend.parts) : `주식 ${trend.parts.filter((p) => p.up).length}/${trend.parts.length}`}</Fact>
            <Fact label="하루 변동"><Tick value={moved ?? null}><Signed value={moved} digits={2} /></Tick></Fact>
            <Fact label={`코스피 ${trend.average}일선`}><Tick value={gap}><Signed value={gap} /></Tick></Fact>
            <Fact label="다음 판단">{monthDay(trend.next)}({weekday(trend.next)})</Fact>
          </dl>
        </div>
        {switching && <div className="flex flex-col gap-0.5 text-sm/relaxed">{switched.map((line) => <p key={line}>{line}</p>)}</div>}
        {age === "late" && <Notice icon={<IconAlertTriangle aria-hidden />}>{monthDay(next)} 종가로 한 판단이 아직 올라오지 않았습니다. 아래는 {monthDay(asOf)} 기준입니다.</Notice>}
        {deciding > 0 && age === "fresh" && (
          <Notice icon={<IconCalendarEvent aria-hidden />}>
            {dayWord(next, now)} 종가로 자금의 {trend.parts.length}분의 {deciding}을 다시 판단합니다. {side ? `지금 가격이면 ${side === "up" ? "주식" : "올웨더"}입니다.` : "코스피가 기준선 근처라 종가에 달렸습니다."}
          </Notice>
        )}
        <p className="flex flex-wrap items-baseline gap-x-4 gap-y-1 text-xs text-muted-foreground tabular-nums sm:text-sm">
          <span>{STRATEGY.name}, {monthDay(asOf)} 종가 기준. 평일 저녁 7시쯤 새로 판단합니다.</span>
          <Link href="/strategy" className={LINK}>{switching ? "몇 주 살지 계산" : "보유 종목과 수량"}</Link>
        </p>
      </>
    )
  }

  return <Stages turns={[...(switched.length ? [closing("KR", next)] : []), lateAt(next), endedAt(next)]} className="mb-6 flex flex-col gap-3">{todo}</Stages>
}

const Headline = ({ label, title }: { label: string; title: string }) => (
  <h1 className="flex flex-col gap-0.5">
    <span className="text-sm font-medium text-muted-foreground">{label}</span>
    <span className="text-4xl font-bold tracking-tight sm:text-5xl">{title}</span>
  </h1>
)

const Fact = ({ label, children }: { label: string; children: React.ReactNode }) => (
  <div className="flex flex-col gap-0.5">
    <dt className="text-xs whitespace-nowrap text-muted-foreground">{label}</dt>
    <dd className="text-sm font-semibold whitespace-nowrap tabular-nums sm:text-lg">{children}</dd>
  </div>
)

export const Notice = ({ icon, children }: { icon: React.ReactNode; children: React.ReactNode }) => (
  <p className="flex gap-2 text-sm/relaxed [&_svg]:mt-0.5 [&_svg]:size-4 [&_svg]:shrink-0">{icon}<span>{children}</span></p>
)
