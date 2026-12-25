"use client"

import { cn } from "@workspace/ui/lib/utils"
import { useState } from "react"

import { ChartTabs } from "@/components/reports/chart-tabs"
import { Signed } from "@/components/signed"
import { swarm } from "@/lib/factory"
import { num, pct } from "@/lib/format"
import type { Factory } from "@/lib/schemas"

import { StateSketch, type MarketState } from "./market-state"

export type StateDot = { key: string; name: string; states: (number | null)[]; look?: "followed" | "chosen" }
const LOOK = { followed: "size-3.5 bg-chart-1", chosen: "size-3.5 bg-chart-3" } as const
const STEP = 11 // px from one row of dots to the next

/**
 * Every strategy as a dot in each state of the market, right of the line when it did better than the KOSPI. Pointing at one
 * finds it in all four. The count up to `until` stands beside the one of all years: it tells what rests on the last few alone.
 */
export function StateDots({ states, dots, until }: { states: MarketState[]; dots: StateDot[]; until: Factory["until"] }) {
  const [over, setOver] = useState<string | null>(null)
  const all = dots.flatMap((d) => d.states.flatMap((v) => v ?? [])), end = Math.ceil(Math.max(...all.map(Math.abs)) / 10) * 10, x = (v: number) => 50 + (v / end) * 48
  const ticks = [-end, -end / 2, 0, end / 2, end], marked = dots.filter((d) => d.look), plain = dots.filter((d) => !d.look)
  const legend = (
    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground" aria-label="범례">
      {marked.map((d) => <li key={d.key} className="flex items-center gap-1.5"><span aria-hidden className={cn("rounded-full", LOOK[d.look!], "size-2.5")} />{d.name}</li>)}
      <li className="flex items-center gap-1.5"><span aria-hidden className="size-2 rounded-full bg-up/60" /><span aria-hidden className="-ms-1 size-2 rounded-full bg-down/60" />아래 표의 나머지 전략 {num(plain.length)}개</li>
    </ul>
  )
  return (
    <ChartTabs
      title={legend} caption="시장 상태별로 전략의 수익률이 코스피보다 연 몇 %p 높거나 낮았는지" head={["전략", ...states.map((s) => s.name)]}
      rows={[["코스피 수익률", ...states.map((s) => pct(s.index))], ...dots.map((d) => [d.name, ...d.states.map((v, i) => (v === null ? "자료 없음" : <span key={i}><Signed value={v} points /></span>))] satisfies [string, ...React.ReactNode[]])]}
    >
      <div className="text-xs">
        {states.map((s, i) => {
          const own = dots.filter((d) => d.states[i] !== null), values = own.map((d) => d.states[i]!), rows = swarm(values, end / 13), high = Math.max(...rows.map(Math.abs)), files = own.filter((d) => d.look !== "chosen"), ahead = files.filter((d) => d.states[i]! > 0).length
          return (
            <div key={s.key} className="grid gap-x-8 gap-y-1 border-b py-4 last:border-0 lg:grid-cols-[17rem_minmax(0,1fr)_7.5rem] lg:items-center lg:py-2">
              <div className="flex items-start gap-3">
                <StateSketch state={s.key} className="mt-0.5" />
                <div className="min-w-0">
                  <h3 className="text-sm font-semibold">{s.name}</h3>
                  <p className="leading-relaxed text-pretty text-muted-foreground">{s.note}. {num(s.months)}개월 동안 코스피는 연 {pct(Math.abs(s.index), 1, false)} {s.index < 0 ? "내렸습니다" : "올랐습니다"}.</p>
                </div>
              </div>
              <div className="relative lg:self-stretch" style={{ minHeight: Math.max(56, (2 * high + 1) * STEP + 28) }}>
                <span aria-hidden className="absolute inset-y-0 left-1/2 w-px bg-foreground/50 lg:-inset-y-2" />
                {own.map((d, k) => {
                  const value = values[k]!, on = over === d.key
                  return (
                    <span
                      key={d.key} onPointerEnter={() => setOver(d.key)} onPointerLeave={() => setOver(null)}
                      className={cn("absolute -translate-1/2 rounded-full p-1", on || d.look ? "z-10" : "", on && "z-20")} style={{ left: `${x(value)}%`, top: `calc(50% + ${rows[k]! * STEP}px)` }}
                    >
                      <span className={cn("block rounded-full ring-2 ring-background transition-opacity", d.look ? LOOK[d.look] : cn("size-2.5", value > 0 ? "bg-up/60" : "bg-down/60"), on && "ring-foreground", over !== null && !on && "opacity-30")} />
                      {on && <span className={cn("pointer-events-none absolute bottom-full rounded-md border bg-popover px-2 py-1 leading-tight whitespace-nowrap text-popover-foreground shadow-md", value > 0.4 * end ? "right-0" : value < -0.4 * end ? "left-0" : "left-1/2 -translate-x-1/2")}>{d.name} <b className="font-semibold"><Signed value={value} points /></b></span>}
                    </span>
                  )
                })}
              </div>
              <p className="lg:text-right"><b className="font-semibold tabular-nums">전략 {num(files.length)}개 중 {num(ahead)}개</b>{" "}<span className="text-muted-foreground lg:block">코스피보다 높음</span>{" "}<span className="text-muted-foreground lg:block">({until.year}년까지는 {num(until.files[i]!.ahead)}개)</span></p>
            </div>
          )
        })}
        <div aria-hidden className="grid gap-x-8 text-[0.6875rem] text-muted-foreground tabular-nums lg:grid-cols-[17rem_minmax(0,1fr)_7.5rem]">
          <span className="lg:text-right">코스피와의 차이(연)</span>
          <span className="relative h-4">{ticks.map((t) => <span key={t} className={cn("absolute whitespace-nowrap", t === -end ? "left-0" : t === end ? "right-0" : "-translate-x-1/2")} style={Math.abs(t) === end ? undefined : { left: `${x(t)}%` }}>{t === 0 ? "코스피" : `${pct(t, 0)}p`}</span>)}</span>
        </div>
      </div>
    </ChartTabs>
  )
}
