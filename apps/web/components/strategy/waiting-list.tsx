"use client"

import { useRef, useState } from "react"

import { LiveDayChange, LivePrice } from "@/components/live/live"
import { IndustryLink } from "@/components/market/industry-link"
import { ShowAll } from "@/components/market/show-all"
import { StockName } from "@/components/stock/stock-name"
import { PLACE } from "@/lib/moments"
import type { IndexState } from "@/lib/schemas"
import { waitingText } from "@/lib/sizing"

import type { Candidate } from "./order-table"

export type Waiting = Pick<Candidate, "market" | "ticker" | "name" | "price" | "rs" | "industry" | "stage" | "reason">

const FIRST = 5

/** The shares of one country the strategy would buy next, strongest first, with why each may be bought and how it trades now. */
export function WaitingList({ state, average, items }: { state: IndexState; average: number; items: Waiting[] }) {
  const [all, setAll] = useState(false), list = useRef<HTMLOListElement>(null), title = `${PLACE[state.market]} 종목`
  return (
    <section aria-label={`매수 대기 ${title}`} className="flex flex-col overflow-hidden rounded-xl border bg-card">
      <header className="flex flex-col gap-0.5 border-b px-4 py-3">
        <h3 className="text-sm font-semibold">{title}</h3>
        <p className="text-xs/relaxed text-muted-foreground">{items.length ? waitingText(state, average) : `지금은 조건에 맞는 ${title}이 없습니다.`}</p>
      </header>
      {items.length > 0 && (
        <ol ref={list} className="divide-y">
          {items.slice(0, all ? undefined : FIRST).map((s, i) => (
            <li key={s.ticker} className="grid grid-cols-[1rem_minmax(0,1fr)_2rem_5rem] items-center gap-x-3 px-4 py-2.5 text-sm">
              <span className="text-xs text-muted-foreground tabular-nums">{i + 1}</span>
              <span className="flex min-w-0 flex-col gap-0.5">
                <span className="flex min-w-0 items-baseline gap-2">
                  <span className="truncate font-medium"><StockName name={s.name} ticker={s.ticker} /></span>
                  {s.industry && <IndustryLink market={s.market} name={s.industry} stage={s.stage} className="max-w-40 shrink-0 truncate text-xs text-muted-foreground max-sm:hidden" />}
                </span>
                <span className="text-xs/snug text-pretty text-muted-foreground">{s.reason}</span>
              </span>
              <span className="flex flex-col items-end leading-tight"><span className="font-semibold tabular-nums">{s.rs ?? "–"}</span><span className="text-[0.7rem] text-muted-foreground">RS</span></span>
              <span className="flex flex-col items-end leading-tight">
                <LivePrice ticker={s.ticker} market={s.market} close={s.price} />
                <LiveDayChange ticker={s.ticker} className="text-xs" />
              </span>
            </li>
          ))}
        </ol>
      )}
      {items.length > FIRST && <div className="flex border-t p-2"><ShowAll list={list} first={FIRST} label={`${title} ${items.length}개 모두 보기`} all={all} onAll={setAll} /></div>}
    </section>
  )
}
