"use client"

import { IconAlertTriangle, IconCalendarEvent, IconTrendingDown, IconWalletOff } from "@tabler/icons-react"
import { cn } from "@workspace/ui/lib/utils"
import Link from "next/link"

import { Tick, useFreshQuotes } from "@/components/live/live"
import { Stages } from "@/components/live/stages"
import { Signed } from "@/components/signed"
import { isPast, SIDE, TradeList, turnsOf } from "@/components/today/trade-list"
import { bookNow, NEAR, roomTo, type Holding } from "@/lib/book"
import { pct } from "@/lib/format"
import { gapNow, leaning, type Gap } from "@/lib/gap"
import type { HeldShare, Pending } from "@/lib/holdings"
import { dayWord, isLate, isOver, lateAt, monthDay, openingText, weekday } from "@/lib/moments"
import { closing } from "@/lib/prices/session"

export type Dual = { title: string; decision: string[]; parts: { up: boolean; next: string }[]; index: Gap & { average: number }; funds: Holding[] }

/** Lines that only say that a part was decided again, or that nothing came of it. */
const QUIET = /^변경 없음|새로 판단했습니다\.$/

const stateOf = (parts: Dual["parts"]) => {
  const up = parts.filter((p) => p.up).length
  return !up ? "올웨더" : up === parts.length ? "RS 상위 주식" : `주식 ${parts.length}분의 ${up}`
}

/**
 * What to do today, first and largest; then for each of the two strategies what it holds, how that is doing, and how far
 * it is from its next decision. The decision is the last evening's and stays; only what is measured against it moves.
 */
export function Answer({ pending, unfunded, stuck, dual, held, book, asOf, next, usdkrw }: {
  pending: Pending[]
  /** Signals the model book has no money left for. */
  unfunded: Pending[]
  /** The day the model book has not got past: nothing is known about its trades then. */
  stuck: string | null
  dual: Dual
  held: HeldShare[]
  book: { name: string; nav: number; today: number | null; total: number }
  asOf: string
  /** The Korean session after `asOf`: its open is the one to trade at, its evening brings the next update. */
  next: string
  usdkrw: number
}) {
  const quotes = useFreshQuotes([...held, ...dual.funds, { ticker: "KOSPI" }, { ticker: "USDKRW" }].map((h) => h.ticker))
  const switched = dual.decision.filter((line) => !QUIET.test(line)), deciding = dual.parts.filter((p) => p.next === next).length
  const gap = gapNow(dual.index, quotes.KOSPI, "KR", next)?.gap ?? dual.index.gap, side = leaning(gap)
  const rooms = held.flatMap((h) => (h.stop == null || h.leaving ? [] : [{ ...h, room: roomTo(h.stop, quotes[h.ticker]?.price ?? h.price) }])).sort((a, b) => a.room - b.room)
  const below = rooms.filter((r) => r.room <= 0), near = rooms.filter((r) => r.room > 0 && r.room <= NEAR)
  const nextDay = dual.parts.map((p) => p.next).sort()[0]!
  const funds = bookNow(dual.funds, 1, quotes, usdkrw), shares = bookNow(held, book.nav, quotes, usdkrw)
  const total = ((1 + book.total / 100) * (1 + (shares?.since ?? 0) / 100) - 1) * 100

  /** What to do, as it reads at a moment: trades are over once their session has ended. */
  function todo(at: Date, now: Date | null) {
    const due = pending.filter((t) => !isPast(t, at)), skipped = unfunded.filter((t) => !isPast(t, at)), late = isLate(next, at), switching = switched.length > 0 && !isOver("KR", next, at)
    const count = (side: Pending["side"]) => due.filter((t) => t.side === side).length
    const headline = [switching && "듀얼 모멘텀 교체", count("buy") > 0 && `매수 ${count("buy")}종목`, count("sell") > 0 && `매도 ${count("sell")}종목`].filter((part) => part !== false)
    return (
      <>
        <div className="flex flex-col gap-1">
          <h1 className="flex flex-col gap-0.5">
            <span className="text-sm font-medium text-muted-foreground">오늘 할 일</span>
            <span className="text-4xl font-bold tracking-tight break-keep sm:text-5xl">
              {headline.length ? headline.map((part, i) => <span key={part} className="inline-block">{part}{i < headline.length - 1 && <>,&nbsp;</>}</span>) : late || stuck ? "자료 갱신 지연" : "매매 없음"}
            </span>
          </h1>
          <p className="text-xs break-keep text-muted-foreground tabular-nums">{monthDay(asOf)} 종가로 판단했습니다. 평일 저녁 7시쯤 새로 판단합니다.</p>
        </div>

        {late && <Notice icon={<IconAlertTriangle aria-hidden />}>{monthDay(next)} 종가로 한 판단이 아직 올라오지 않았습니다. 아래는 {monthDay(asOf)} 기준입니다.</Notice>}
        {stuck && <Notice icon={<IconAlertTriangle aria-hidden />}>{book.name}의 보유 종목이 {monthDay(stuck)} 이후 갱신되지 않아 오늘 매매를 알 수 없습니다.</Notice>}
        <TradeList due={due} now={now} />
        {switching && (
          <div className="flex flex-col gap-0.5 text-sm/relaxed break-keep">
            <p className="font-semibold">{dual.title}</p>
            {switched.map((line) => <p key={line}>{line}</p>)}
          </div>
        )}
        {(switching || count("buy") > 0) && <Link href={switching ? "/ideas?list=steady" : "/ideas?list=signal"} className="tap-area self-start text-sm font-medium text-primary underline-offset-4 hover:underline">몇 주 살지 계산</Link>}
        {skipped.length > 0 && (
          <Notice icon={<IconWalletOff aria-hidden />}>
            매수 신호 <Link href="/ideas?list=signal" className="font-medium underline-offset-4 hover:underline">{skipped.map((t) => t.name).join(", ")}</Link>: {book.name}에 남은 자금이 없어 매수하지 않습니다.
          </Notice>
        )}
        {below.length > 0 && (
          <Notice icon={<IconTrendingDown aria-hidden className="text-down" />}>지금 손절가 아래: {below.map((r) => r.name).join(", ")}. 종가도 아래면 다음 시가에 매도합니다.</Notice>
        )}
        {near.length > 0 && (
          <Notice icon={<IconAlertTriangle aria-hidden />}>손절가까지 {NEAR}% 이내: {near.map((r) => `${r.name} ${pct(-r.room)}`).join(", ")}</Notice>
        )}
        {deciding > 0 && !late && (
          <Notice icon={<IconCalendarEvent aria-hidden />}>
            {dayWord(next, now)} 종가로 {dual.title} 자금의 {dual.parts.length}분의 {deciding}을 다시 판단합니다. {side ? `지금 가격이면 ${side === "up" ? "주식" : "올웨더"}입니다.` : "코스피가 기준선 근처라 종가에 달렸습니다."}
          </Notice>
        )}
        {pending.filter((t) => isPast(t, at)).map((t) => <p key={`${t.side}-${t.ticker}`} className="text-xs break-keep text-muted-foreground tabular-nums">{openingText(t.market, t.day, now)}에 {SIDE[t.side]}한 종목: {t.name}</p>)}
      </>
    )
  }

  return (
    <header className="mb-6 grid gap-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)] lg:gap-10">
      <Stages turns={[...turnsOf([...pending, ...unfunded]), ...(switched.length ? [closing("KR", next)] : []), lateAt(next)]} className="flex min-w-0 flex-col gap-3">{todo}</Stages>

      <ul className="grid grid-cols-2 gap-px self-start overflow-hidden rounded-xl border bg-border" aria-label="전략별 상태">
        <Tile href="#report-strategy" name={dual.title} state={stateOf(dual.parts)} rows={[
          { label: "하루 변동", value: <Tick value={funds?.today ?? null}><Signed value={funds?.today} digits={2} /></Tick> },
          { label: `${dual.index.average}일선 대비`, value: <Tick value={gap}><Signed value={gap} /></Tick> },
          { label: "다음 판단", value: <>{monthDay(nextDay)}({weekday(nextDay)})</> },
        ]} />
        <Tile href="#book" name={book.name} state={`${held.length}종목`} rows={[
          { label: "하루 변동", value: <Tick value={shares?.today ?? book.today}><Signed value={shares?.today ?? book.today} digits={2} /></Tick> },
          ...(rooms[0] ? [{ label: "손절가까지", value: <><span className="truncate font-normal text-muted-foreground">{rooms[0].name}</span> <Tick value={rooms[0].room} className={cn("shrink-0", rooms[0].room <= 0 && "text-down")}>{rooms[0].room <= 0 ? "이탈" : pct(-rooms[0].room)}</Tick></> }] : []),
          { label: "누적 수익률", value: <Tick value={total}><Signed value={total} /></Tick> },
        ]} />
      </ul>
    </header>
  )
}

function Notice({ icon, children }: { icon: React.ReactNode; children: React.ReactNode }) {
  return <p className="flex gap-2 text-sm/relaxed break-keep [&_svg]:mt-0.5 [&_svg]:size-4 [&_svg]:shrink-0">{icon}<span>{children}</span></p>
}

function Tile({ href, name, state, rows }: { href: string; name: string; state: string; rows: { label: string; value: React.ReactNode }[] }) {
  return (
    <li className="flex min-w-0 flex-col gap-2 bg-card p-3 sm:p-4">
      <div className="flex min-w-0 flex-col gap-0.5">
        <a href={href} className="tap-area truncate text-xs text-muted-foreground underline-offset-4 hover:underline">{name}</a>
        <p className="text-xl font-bold tracking-tight sm:text-2xl">{state}</p>
      </div>
      <dl className="flex flex-col gap-1 text-xs">
        {rows.map((row) => (
          <div key={row.label} className="flex items-baseline justify-between gap-2">
            <dt className="shrink-0 text-muted-foreground">{row.label}</dt>
            <dd className="flex min-w-0 gap-1 font-semibold tabular-nums">{row.value}</dd>
          </div>
        ))}
      </dl>
    </li>
  )
}
