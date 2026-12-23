"use client"

import { Select, SelectContent, SelectGroup, SelectItem, SelectLabel, SelectTrigger, SelectValue } from "@workspace/ui/components/select"
import { cn } from "@workspace/ui/lib/utils"
import { useMemo, useState } from "react"

import { endsOf } from "@/components/charts/dots"
import { Signed } from "@/components/signed"
import { num, pct } from "@/lib/format"
import { useQueryState } from "@/lib/query"
import type { Growth } from "@/lib/schemas"

export type Period = { key: "old" | "seen" | "later"; role: string; span: string }
/** One way to combine the signals: its choice on every axis, and its yearly lead over the index in each period. */
export type Combo = { kind: "setting" | "best" | "start"; at: number[]; old: number; seen: number; later: number }

const NAMES: Partial<Record<Combo["kind"], string>> = { start: "신호 묶음", best: "고른 기간 1위" }
const X = [2, 50, 98] // where each period stands, in % of the plot
const GUTTER = 44 // px at the right for the numbers of the scale, the same as me-11 and right-11 below

/**
 * Every line is one combination, followed through three periods. They were picked on the middle one, so what they did before
 * and after shows how much of that was luck. The nearest line under the pointer, or the arrow keys, brings up its details,
 * and with them the combinations that differ in one condition: a result worth trusting survives such a change.
 */
export function PeriodsChart({ combos, axes, average, periods }: { combos: Combo[]; axes: Growth["axes"]; average: Growth["average"]; periods: Period[] }) {
  const sorted = useMemo(() => [...combos].sort((a, b) => b.later - a.later), [combos])
  const near = useMemo(() => sorted.map((own) => sorted.flatMap((other, to) => {
    const changed = own.at.flatMap((place, axis) => (place === other.at[axis] ? [] : [axis]))
    return changed.length === 1 ? [{ to, axis: changed[0]! }] : []
  })), [sorted])
  const bundle = sorted.findIndex((c) => c.kind === "start")
  const [picked, setPicked] = useState(bundle), [over, setOver] = useState<number | null>(null)
  const [asked, setTrait] = useQueryState("trait", "none")
  const active = over ?? picked, own = sorted[active]!
  const [axis, value] = asked.split(".").map(Number) as [number, number], trait = axes[axis]?.values[value] === undefined ? "none" : asked
  const matches = (c: Combo) => trait === "none" || c.at[axis] === value
  const nameOf = (i: number) => NAMES[sorted[i]!.kind] ?? `그 뒤 ${i + 1}위 조합`

  const [least, most] = endsOf(sorted.flatMap((c) => [c.old, c.seen, c.later]), 10), y = (v: number) => ((most - v) / (most - least)) * 100
  const steps = Array.from({ length: (most - least) / 10 + 1 }, (_, i) => least + i * 10)
  const path = (c: Pick<Combo, "old" | "seen" | "later">) => periods.map((p, i) => `${i ? "L" : "M"}${X[i]} ${y(c[p.key]).toFixed(2)}`).join("")

  function nearest(event: React.MouseEvent) {
    const box = event.currentTarget.getBoundingClientRect(), px = ((event.clientX - box.left) / (box.width - GUTTER)) * 100, at = most - ((event.clientY - box.top) / box.height) * (most - least)
    const left = px < X[1]! ? 0 : 1, share = Math.min(1, Math.max(0, (px - X[left]!) / (X[left + 1]! - X[left]!)))
    const [a, b] = [periods[left]!.key, periods[left + 1]!.key]
    let best = 0, away = Infinity
    sorted.forEach((c, i) => {
      const gap = Math.abs(c[a] + (c[b] - c[a]) * share - at)
      if (matches(c) && gap < away) { away = gap; best = i }
    })
    return best
  }
  const go = (to: number) => { setOver(null); setPicked(to) }
  function onKey(event: React.KeyboardEvent) {
    const step = { ArrowUp: -1, ArrowLeft: -1, ArrowDown: 1, ArrowRight: 1, PageUp: -10, PageDown: 10 }[event.key]
    const next = event.key === "Home" ? 0 : event.key === "End" ? sorted.length - 1 : event.key === "Escape" ? bundle : step ? Math.min(sorted.length - 1, Math.max(0, active + step)) : undefined
    if (next === undefined) return
    event.preventDefault()
    go(next)
  }

  const chosen = sorted.filter(matches), ahead = chosen.filter((c) => c.later > 0).length
  const start = sorted[bundle]!, differs = axes.flatMap((a, i) => (own.at[i] === start.at[i] ? [] : [{ name: a.name, value: a.values[own.at[i]!]!, was: a.values[start.at[i]!]! }]))
  const neighbours = near[active]!, close = new Set(neighbours.map((n) => n.to))
  const opacity = (c: Combo, i: number) => (!matches(c) ? 0.05 : close.has(i) ? 1 : trait === "none" ? 0.3 : 0.5)
  return (
    <div className="grid gap-x-8 gap-y-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
      <figure className="flex min-w-0 flex-col gap-3">
        <figcaption className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2 text-xs">
          <span className="flex flex-wrap items-center gap-x-4 gap-y-1 text-muted-foreground">
            <span className="inline-flex items-center gap-1.5"><span aria-hidden className="h-0.5 w-4 bg-up" />그 뒤 지수를 앞섬</span>
            <span className="inline-flex items-center gap-1.5"><span aria-hidden className="h-0.5 w-4 bg-down" />뒤짐</span>
            <span className="inline-flex items-center gap-1.5"><span aria-hidden className="w-4 border-t-2 border-dashed border-muted-foreground" />모든 조합의 평균</span>
          </span>
          <Trait axes={axes} value={trait} onPick={setTrait} />
        </figcaption>
        <div className="relative me-11 h-5 text-xs">
          {periods.map((p, i) => <span key={p.key} className={cn("absolute whitespace-nowrap", i === 1 ? "-translate-x-1/2" : i === 2 && "-translate-x-full")} style={{ left: `${i * 50}%` }}><span className="font-semibold">{p.role}</span> <span className="text-muted-foreground tabular-nums max-sm:hidden">{p.span}</span></span>)}
        </div>
        <div
          role="slider" tabIndex={0} aria-label="조합" aria-valuemin={1} aria-valuemax={sorted.length} aria-valuenow={active + 1}
          aria-valuetext={`${nameOf(active)}. 연 초과수익 ${periods.map((p) => `${p.role} ${pct(own[p.key])}p`).join(", ")}`}
          onKeyDown={onKey} onPointerMove={(e) => e.pointerType === "mouse" && setOver(nearest(e))} onPointerLeave={() => setOver(null)} onClick={(e) => go(nearest(e))}
          className="relative h-88 cursor-pointer rounded-lg outline-none focus-visible:ring-2 focus-visible:ring-ring sm:h-104"
        >
          {steps.map((v) => (
            <span key={v} aria-hidden className={cn("absolute inset-x-0 border-t text-[0.65rem] text-muted-foreground tabular-nums", v === 0 ? "border-foreground/50" : "border-border/70")} style={{ top: `${y(v)}%` }}>
              <span className={cn("absolute right-0 bg-background ps-1", v === least ? "bottom-0" : "-translate-y-1/2")}>{v === 0 ? "지수" : `${pct(v, 0)}p`}</span>
            </span>
          ))}
          <div aria-hidden className="absolute inset-y-0 right-11 left-0">
            <svg viewBox="0 0 100 100" preserveAspectRatio="none" className="absolute inset-0 size-full overflow-visible" fill="none">
              {sorted.map((c, i) => <path key={i} d={path(c)} vectorEffect="non-scaling-stroke" strokeWidth={close.has(i) ? 1.75 : 1} className={c.later > 0 ? "stroke-up" : "stroke-down"} opacity={opacity(c, i)} />)}
              <path d={path(average)} vectorEffect="non-scaling-stroke" strokeWidth={2} strokeDasharray="6 4" className="stroke-muted-foreground" />
              <path d={path(own)} vectorEffect="non-scaling-stroke" strokeWidth={6} className="stroke-background" />
              <path d={path(own)} vectorEffect="non-scaling-stroke" strokeWidth={2.5} strokeLinejoin="round" className="stroke-foreground" />
            </svg>
            {periods.map((p, i) => (
              <span key={p.key} className="pointer-events-none absolute" style={{ left: `${X[i]}%`, top: `${y(own[p.key])}%` }}>
                <span className="absolute size-2.5 -translate-1/2 rounded-full border-2 border-background bg-foreground" />
                <span className={cn("absolute bg-background/85 px-1 text-xs font-semibold whitespace-nowrap tabular-nums", i === 1 ? "bottom-2 -translate-x-1/2" : i === 2 ? "right-2 bottom-1" : "bottom-1 left-2")}>{pct(own[p.key])}p</span>
              </span>
            ))}
          </div>
        </div>
        <p className="text-xs text-muted-foreground" role="status">
          {trait === "none" ? "조합" : `${axes[axis]!.name} ‘${axes[axis]!.values[value]}’ 조합`} {num(chosen.length)}개 중 그 뒤에도 지수를 앞선 것은 <span className="font-medium text-foreground">{num(ahead)}개</span>, 평균은 {pct(chosen.reduce((sum, c) => sum + c.later, 0) / Math.max(1, chosen.length))}p입니다.
        </p>
      </figure>

      <div className="flex min-w-0 flex-col gap-4 text-xs">
        <div>
          <h3 className="mb-1 flex items-center gap-2 text-sm font-semibold"><span aria-hidden className="h-0.5 w-4 bg-foreground" />{nameOf(active)}</h3>
          <table className="w-full tabular-nums [&_td]:py-1.5 [&_td]:text-right [&_th]:py-1.5 [&_th]:font-normal [&_tr]:border-b">
            <caption className="sr-only">{nameOf(active)}의 기간별 연 초과수익</caption>
            <thead className="text-muted-foreground"><tr><th scope="col" className="text-left">연 초과수익</th><th scope="col" className="text-right">이 조합</th><th scope="col" className="text-right">전체 평균</th></tr></thead>
            <tbody>{periods.map((p) => <tr key={p.key}><th scope="row" className="text-left">{p.role} <span className="text-muted-foreground">{p.span}</span></th><td className="font-semibold"><Signed value={own[p.key]} />p</td><td className="text-muted-foreground">{pct(average[p.key])}p</td></tr>)}</tbody>
          </table>
        </div>
        {neighbours.length > 0 && (
          <div>
            <h4 className="flex justify-between gap-3 text-muted-foreground"><span>조건 하나만 바꾸면</span><span>그 뒤</span></h4>
            <ul className="divide-y">
              {neighbours.map((n) => (
                <li key={n.to}>
                  <button type="button" onClick={() => go(n.to)} className="flex w-full items-baseline justify-between gap-3 rounded-sm py-1.5 text-left break-keep underline-offset-4 outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring">
                    <span><span className="text-muted-foreground">{axes[n.axis]!.name}</span> <span className="font-medium">{axes[n.axis]!.values[sorted[n.to]!.at[n.axis]!]}</span></span>
                    <span className="shrink-0"><Signed value={sorted[n.to]!.later} />p</span>
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}
        {active === bundle ? (
          <details>
            <summary className="tap-area w-fit cursor-pointer text-muted-foreground underline-offset-4 hover:text-foreground hover:underline">고른 조건 {axes.length}개</summary>
            <Choices rows={axes.map((a, i) => ({ name: a.name, value: a.values[own.at[i]!]! }))} />
          </details>
        ) : (
          <div>
            <h4 className="text-muted-foreground">신호 묶음과 다른 조건 {differs.length}개</h4>
            <Choices rows={differs} />
            {picked !== bundle && <button type="button" onClick={() => go(bundle)} className="tap-area mt-3 underline underline-offset-4">신호 묶음으로 돌아가기</button>}
          </div>
        )}
      </div>
    </div>
  )
}

const Choices = ({ rows }: { rows: { name: string; value: string; was?: string }[] }) => (
  <dl className="mt-1.5 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
    {rows.map((r) => <div key={r.name} className="contents"><dt className="text-muted-foreground">{r.name}</dt><dd className="text-right break-keep"><span className="font-medium">{r.value}</span>{r.was && <span className="text-muted-foreground"> ({r.was})</span>}</dd></div>)}
  </dl>
)

/** Any one choice of any axis, to see where the combinations that share it ended up. */
function Trait({ axes, value, onPick }: { axes: Growth["axes"]; value: string; onPick: (trait: string | null) => void }) {
  const items = [{ value: "none", label: "모든 조합" }, ...axes.flatMap((a, i) => a.values.map((v, j) => ({ value: `${i}.${j}`, label: `${a.name}: ${v}` })))]
  return (
    <Select value={value} onValueChange={(next) => onPick(next as string | null)} items={items}>
      <SelectTrigger aria-label="강조할 조건" className="max-w-64"><SelectValue /></SelectTrigger>
      <SelectContent>
        <SelectItem value="none">모든 조합</SelectItem>
        {axes.map((a, i) => <SelectGroup key={a.name}><SelectLabel>{a.name}</SelectLabel>{a.values.map((v, j) => <SelectItem key={v} value={`${i}.${j}`}>{v}</SelectItem>)}</SelectGroup>)}
      </SelectContent>
    </Select>
  )
}
