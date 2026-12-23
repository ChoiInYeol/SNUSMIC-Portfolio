"use client"

import { cn } from "@workspace/ui/lib/utils"
import { useRef } from "react"

import { Signed } from "@/components/signed"

import { changes, meanOf, nameOf, type Axes, type Combo, type Period } from "./combos"
import { PeriodsChart } from "./periods-chart"
import { shade } from "./shades"

/** One combination in words and numbers: its three periods beside those of its neighbours and of all, and what it chose. */
export function ComboPanel({ combos, axes, average, periods, period, near, active, base, picked, lit, onOver, onPick }: {
  combos: Combo[]
  axes: Axes
  average: Record<Period["key"], number>
  periods: Period[]
  period: Period
  near: number[][]
  active: number
  /** The one it is compared with. */
  base: number
  picked: number | null
  lit: boolean[]
  onOver: (combo: number | null) => void
  onPick: (combo: number | null) => void
}) {
  const title = useRef<HTMLHeadingElement>(null)
  /** The button just used may be gone with the next list, so the focus moves to the name. */
  const go = (combo: number | null) => { onPick(combo); title.current?.focus({ preventScroll: true }) }
  const own = combos[active]!, around = (p: Period) => meanOf(near[active]!.map((i) => combos[i]![p.key])), relatives = [...near[active]!].sort((a, b) => combos[b]![period.key] - combos[a]![period.key]), differs = changes(axes, own, combos[base]!)
  const rows = [
    { name: "이 조합", key: <span className="h-0.5 w-4 bg-foreground" />, value: (p: Period) => own[p.key], strong: true },
    { name: "이웃 평균", key: <span className="h-0.5 w-4" style={{ background: shade(around(period) ?? 0) }} />, value: around },
    { name: "전체 평균", key: <span className="w-4 border-t-2 border-dashed border-muted-foreground" />, value: (p: Period) => average[p.key] },
  ]
  return (
    <div className="flex min-w-0 flex-col gap-4 text-xs">
      <div className="flex items-baseline justify-between gap-3">
        <h3 ref={title} tabIndex={-1} className="text-sm font-semibold outline-none">{nameOf(combos, active)}{own.kind === "setting" && " 조합"}</h3>
        {picked !== null && <button type="button" onClick={() => go(null)} className="tap-area rounded-sm text-muted-foreground underline underline-offset-4 outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring">신호 묶음으로</button>}
      </div>
      <div className="relative isolate">
        <span aria-hidden className="absolute inset-y-0 -z-10 w-[calc((100%-4.75rem)/3)] rounded-md bg-muted/70 transition-[left] duration-300 motion-reduce:transition-none" style={{ left: `calc(4.75rem + (100% - 4.75rem) / 3 * ${periods.indexOf(period)})` }} />
        <div aria-hidden className="grid grid-cols-[4.75rem_repeat(3,1fr)] py-1.5 text-center">
          <span className="text-left text-muted-foreground">연 초과수익</span>
          {periods.map((p) => <span key={p.key} className="min-w-0"><span className={cn("block", p === period && "font-semibold")}>{p.role}</span><span className="block text-[0.65rem] tracking-tight break-keep text-muted-foreground tabular-nums">{p.span.split("~")[0]}~<wbr />{p.span.split("~")[1]}</span></span>)}
        </div>
        <PeriodsChart combos={combos} periods={periods} period={period} average={average} relatives={relatives} active={active} lit={lit} onOver={onOver} onPick={onPick} />
        <table className="mt-2 w-full table-fixed tabular-nums [&_td]:py-1.5 [&_td]:text-center [&_th]:py-1.5 [&_tr]:border-t">
          <caption className="sr-only">{nameOf(combos, active)}, 이웃, 전체의 기간별 연 초과수익</caption>
          <colgroup><col className="w-19" /><col span={periods.length} /></colgroup>
          <thead className="sr-only"><tr><th scope="col">연 초과수익</th>{periods.map((p) => <th key={p.key} scope="col">{p.role} {p.span}</th>)}</tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.name}>
                <th scope="row" className="text-left font-normal whitespace-nowrap"><span className="flex items-center gap-1.5">{r.key}{r.name}</span></th>
                {periods.map((p) => { const v = r.value(p); return <td key={p.key} className={r.strong ? "font-semibold" : undefined}>{v == null ? <span className="text-muted-foreground">없음</span> : <><Signed value={v} />p</>}</td> })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {active === base ? (
        <details>
          <summary className="tap-area w-fit cursor-pointer text-muted-foreground underline-offset-4 hover:text-foreground hover:underline">고른 조건 {axes.length}개</summary>
          <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
            {axes.map((a, i) => <div key={a.name} className="contents"><dt className="text-muted-foreground">{a.name}</dt><dd className="text-right font-medium break-keep">{a.values[own.at[i]!]}</dd></div>)}
          </dl>
        </details>
      ) : (
        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
          <div className="contents text-muted-foreground"><dt>{nameOf(combos, base)}{combos[base]!.kind === "start" ? "과" : "와"} 다른 조건</dt><dd className="text-right">{differs.length}개</dd></div>
          {differs.map((c) => <div key={c.name} className="contents"><dt className="text-muted-foreground">{c.name}</dt><dd className="text-right break-keep"><span className="font-medium">{c.value}</span> <span className="text-muted-foreground">({c.was})</span></dd></div>)}
        </dl>
      )}
      {relatives.length > 0 && (
        <div>
          <h4 className="flex justify-between gap-3 text-muted-foreground"><span>조건 하나만 바꾸면</span><span>{period.role}</span></h4>
          <ul className="divide-y">
            {relatives.map((to) => {
              const [change] = changes(axes, combos[to]!, own)
              return (
                <li key={to}>
                  <button type="button" onClick={() => go(to)} className="flex w-full items-baseline justify-between gap-3 rounded-sm py-1.5 text-left break-keep underline-offset-4 outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring">
                    <span><span className="text-muted-foreground">{change!.name}</span> <span className="font-medium">{change!.value}</span></span>
                    <span className="shrink-0"><Signed value={combos[to]![period.key]} />p</span>
                  </button>
                </li>
              )
            })}
          </ul>
        </div>
      )}
    </div>
  )
}
