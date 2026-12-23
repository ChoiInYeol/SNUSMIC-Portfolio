"use client"

import { cn } from "@workspace/ui/lib/utils"

import { endsOf } from "@/components/charts/dots"
import { pct } from "@/lib/format"

import { lead, nameOf, type Combo, type Period } from "./combos"
import { shade } from "./shades"

const X = [50, 150, 250] // the middle of each period's column, of 300

/**
 * Every line is one combination, followed through three periods, in the colour its node has on the map. They were picked on
 * the middle one, so what they did before and after shows how much of that was luck. The line under the pointer, or the
 * arrow keys, chooses the same combination as the map.
 */
export function PeriodsChart({ combos, periods, period, average, relatives, active, lit, onOver, onPick }: {
  combos: Combo[]
  periods: Period[]
  period: Period
  average: Record<Period["key"], number>
  /** The ones a single condition away from the active one. */
  relatives: number[]
  active: number
  lit: boolean[]
  onOver: (combo: number | null) => void
  onPick: (combo: number | null) => void
}) {
  const own = combos[active]!, close = new Set(relatives), all = lit.every(Boolean)
  const [least, most] = endsOf(combos.flatMap((c) => [c.old, c.seen, c.later]), 10), y = (v: number) => ((most - v) / (most - least)) * 100
  const steps = Array.from({ length: Math.floor((most - least) / 20) + 1 }, (_, i) => Math.ceil(least / 20) * 20 + i * 20).filter((v) => v <= most)
  const path = (c: Record<Period["key"], number>) => periods.map((p, i) => `${i ? "L" : "M"}${X[i]} ${y(c[p.key]).toFixed(2)}`).join("")

  function nearest(event: React.MouseEvent) {
    const box = event.currentTarget.getBoundingClientRect(), x = ((event.clientX - box.left) / box.width) * 300, at = most - ((event.clientY - box.top) / box.height) * (most - least)
    const left = x < X[1]! ? 0 : 1, share = Math.min(1, Math.max(0, (x - X[left]!) / 100)), [a, b] = [periods[left]!.key, periods[left + 1]!.key]
    let best: number | null = null, away = Infinity
    combos.forEach((c, i) => { const gap = Math.abs(c[a] + (c[b] - c[a]) * share - at); if (lit[i] && gap < away) { away = gap; best = i } })
    return best
  }
  function onKey(event: React.KeyboardEvent) {
    const step = { ArrowUp: -1, ArrowLeft: -1, ArrowDown: 1, ArrowRight: 1, PageUp: -10, PageDown: 10 }[event.key], end = combos.length - 1
    if (event.key === "Escape") onPick(null)
    else if (event.key === "Home") onPick(0)
    else if (event.key === "End") onPick(end)
    else if (step) onPick(Math.min(end, Math.max(0, active + step)))
    else return
    event.preventDefault()
  }

  return (
    <div className="relative h-44">
      {steps.map((v) => (
        <span key={v} aria-hidden className={cn("absolute inset-x-0 border-t text-[0.65rem] text-muted-foreground tabular-nums", v === 0 ? "border-foreground/50" : "border-border")} style={{ top: `${y(v)}%` }}>
          <span className={cn("absolute left-0 bg-background pe-1.5", v === least ? "bottom-0" : "-translate-y-1/2")}>{v === 0 ? "지수" : `${pct(v, 0)}p`}</span>
        </span>
      ))}
      <div
        role="slider" tabIndex={0} aria-label="조합" aria-valuemin={1} aria-valuemax={combos.length} aria-valuenow={active + 1}
        aria-valuetext={`${nameOf(combos, active)}. 연 초과수익 ${periods.map((p) => `${p.role} ${lead(own[p.key])}`).join(", ")}`}
        onKeyDown={onKey} onPointerMove={(e) => e.pointerType === "mouse" && onOver(nearest(e))} onPointerLeave={() => onOver(null)} onClick={(e) => onPick(nearest(e))}
        className="absolute inset-y-0 right-0 left-19 cursor-pointer rounded-sm outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        <svg aria-hidden viewBox="0 0 300 100" preserveAspectRatio="none" fill="none" strokeLinejoin="round" className="absolute inset-0 size-full overflow-visible [&_path]:transition-[stroke] [&_path]:duration-500 [&_path]:[vector-effect:non-scaling-stroke] motion-reduce:[&_path]:transition-none">
          {combos.map((c, i) => <path key={i} d={path(c)} strokeWidth={close.has(i) ? 1.75 : 1} opacity={!lit[i] ? 0.05 : close.has(i) ? 1 : all ? 0.3 : 0.55} style={{ stroke: shade(c[period.key]) }} />)}
          <path d={path(average)} strokeWidth={2} strokeDasharray="5 4" className="stroke-muted-foreground" />
          <path d={path(own)} strokeWidth={6} className="stroke-background" />
          <path d={path(own)} strokeWidth={2.5} className="stroke-foreground" />
        </svg>
        {periods.map((p, i) => <span key={p.key} aria-hidden className="pointer-events-none absolute size-2.5 -translate-1/2 rounded-full border-2 border-background bg-foreground" style={{ left: `${X[i]! / 3}%`, top: `${y(own[p.key])}%` }} />)}
      </div>
    </div>
  )
}
