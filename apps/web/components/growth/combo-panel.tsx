"use client"

import { useRef } from "react"

import { GapBar } from "@/components/charts/spread"
import { StateSketch } from "@/components/lab/market-state"
import type { Calendar } from "@/components/lab/year-rows"
import { Signed } from "@/components/signed"
import { besideIndex, spanText, stretches } from "@/lib/factory"
import { direction } from "@/lib/format"

import { changes, gapOf, partsOf, type Axes, type Combo, type When } from "./combos"
import { YearBars } from "./year-bars"

/** One combination in words and numbers: what it consists of, how it did against the KOSPI by year and by state of the market, and what one other choice would have changed. */
export function ComboPanel({ combos, axes, calendar, until, learned, when, full, near, active, picked, home, onWhen, onOver, onPick }: {
  combos: Combo[]
  axes: Axes
  calendar: Calendar
  until: number
  /** On how many years before its own a yearly choice rests. */
  learned: number
  when: When
  full: { year: number; state: number }
  near: number[][]
  active: number
  picked: number | null
  /** The one shown while the reader has picked none. */
  home: number
  onWhen: (when: When) => void
  onOver: (combo: number | null) => void
  onPick: (combo: number | null) => void
}) {
  const title = useRef<HTMLHeadingElement>(null)
  /** The button just used may be gone with the next list, so the focus moves to the name. */
  const go = (combo: number | null) => { onPick(combo); title.current?.focus({ preventScroll: true }) }
  const own = combos[active]!, gap = gapOf(own, when), [signals, rest] = partsOf(own), { years, index_years, states } = calendar
  const place = when.kind === "all" ? `${years[0]}~${years.at(-1)}년 코스피보다` : when.kind === "year" ? `${years[when.at]}년 코스피보다` : `${states[when.at]!.name}에서 코스피보다`
  const relatives = near[active]!.map((to) => ({ to, change: changes(axes, own, combos[to]!)[0]!, more: gapOf(combos[to]!, when) - gap })).sort((a, b) => b.more - a.more)
  return (
    <div className="flex min-w-0 flex-col gap-5 text-xs">
      <div className="flex flex-col gap-1">
        {own.kind === "rule" && <p className="flex items-center gap-1.5 text-muted-foreground"><span aria-hidden className="size-2 rounded-full border-2 border-chart-1" />듀얼 모멘텀과 가장 비슷한 조합</p>}
        {own.picked.length > 0 && <p className="flex items-center gap-1.5 text-muted-foreground"><span aria-hidden className="size-2 rounded-full border-2 border-chart-3" />그 전 {learned}년 성적으로 {stretches(own.picked, own.picked.map(() => "")).map(spanText).join(", ")}에 고른 조합</p>}
        <h3 ref={title} tabIndex={-1} className="text-base/snug font-semibold text-pretty outline-none">{signals}</h3>
        {rest && <p className="text-sm/snug text-pretty text-muted-foreground">{rest}</p>}
      </div>
      <div>
        <p className="text-muted-foreground">{place}</p>
        <p className={direction(gap) === "down" ? "text-2xl font-bold tracking-tight text-down tabular-nums" : "text-2xl font-bold tracking-tight text-up tabular-nums"}>{besideIndex(gap, when.kind === "year" ? "" : "연 ")}</p>
      </div>
      <YearBars years={years} index={index_years} gaps={own.years} full={full.year} at={when.kind === "year" ? when.at : null} onPick={(at) => onWhen({ kind: "year", at })} />
      <div>
        <h4 id="by-state" className="mb-1 font-medium">시장 상태별 코스피와의 차이(연)</h4>
        <table aria-labelledby="by-state" className="w-full tabular-nums">
          <thead className="text-muted-foreground"><tr><td colSpan={2} /><th scope="col" className="text-right font-normal">전체</th><th scope="col" className="text-right font-normal">{until}년까지</th></tr></thead>
          <tbody>
            {states.map((s, i) => (
              <tr key={s.key} className="border-t">
                <th scope="row" className="py-1.5 text-left font-normal whitespace-nowrap"><span className="flex items-center gap-2"><StateSketch state={s.key} className="h-4 w-7" />{s.name}</span></th>
                <td className="w-14 ps-2"><GapBar value={own.states[i]!} reach={full.state} /></td>
                <td className="w-15 text-right font-medium"><Signed value={own.states[i]} points /></td>
                <td className="w-17 text-right"><Signed value={own.until[i]} points /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {relatives.length > 0 && (
        <div>
          <h4 className="flex justify-between gap-3 font-medium"><span>조건 하나만 바꾸면</span><span className="font-normal text-muted-foreground">수익률 변화{when.kind !== "year" && "(연)"}</span></h4>
          <ul className="divide-y">
            {relatives.map(({ to, change, more }) => (
              <li key={to}>
                <button type="button" onClick={() => go(to)} onPointerEnter={(e) => { if (e.pointerType === "mouse") onOver(null) }} className="flex w-full items-baseline justify-between gap-3 rounded-sm py-1.5 text-left underline-offset-4 outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring">
                  <span><span className="text-muted-foreground">{change.name}:</span> <span className="font-medium">{change.value}</span></span>
                  <span className="shrink-0"><Signed value={more} points /></span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
      <details>
        <summary className="tap-area w-fit cursor-pointer font-medium underline-offset-4 hover:underline">이 조합의 조건 {axes.length}가지 모두 보기</summary>
        <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
          {axes.map((a, i) => <div key={a.name} className="contents"><dt className="text-muted-foreground">{a.name}</dt><dd className="text-right font-medium">{a.values[own.at[i]!]}</dd></div>)}
        </dl>
      </details>
      {picked !== null && picked !== home && <button type="button" onClick={() => go(null)} className="tap-area w-fit rounded-sm text-muted-foreground underline underline-offset-4 outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring">선택 해제</button>}
    </div>
  )
}
