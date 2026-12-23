"use client"

import { cn } from "@workspace/ui/lib/utils"
import { useState } from "react"

/**
 * Which point of a chart is being read, by pointer or by arrow keys. `find` turns a place across the plot (0 to 1) into
 * a point; the keys start from `last`. The readout is spoken only while keys are used.
 */
export function useReading({ last, find, step = 1, leap = 10, home = 0 }: { last: number; find: (share: number) => number; step?: number; leap?: number; home?: number }) {
  const [at, setAt] = useState<number | null>(null)
  const [spoken, setSpoken] = useState(false)
  const inside = (i: number) => Math.min(last, Math.max(0, i))
  const read = (event: React.PointerEvent) => {
    const box = event.currentTarget.getBoundingClientRect()
    setAt(inside(find((event.clientX - box.left) / box.width)))
  }
  function onKeyDown(event: React.KeyboardEvent) {
    const way = { ArrowLeft: -step, ArrowRight: step, PageUp: -leap, PageDown: leap }[event.key]
    const next = event.key === "Home" ? home : event.key === "End" ? last : way ? inside((at ?? last) + way) : undefined
    if (next === undefined) return
    event.preventDefault()
    event.stopPropagation()
    setSpoken(true)
    setAt(next)
  }
  return {
    at, live: spoken ? "polite" as const : "off" as const,
    bind: { role: "img", tabIndex: 0, onKeyDown, onPointerMove: read, onPointerDown: read, onPointerLeave: () => setAt(null), onBlur: () => { setSpoken(false); setAt(null) } },
  }
}

/** A line across the plot, `at` percent from the top, with its value on the right. */
export type Level = { at: number; text: string; strong?: boolean }
/** A label under the plot, `at` percent from the left. A `spare` one gives way on a phone. */
export type Stop = { at: number; text: string; align?: "start" | "middle" | "end"; spare?: boolean }

const PUT = { start: "", middle: "-translate-x-1/2", end: "-translate-x-full" }

/**
 * The frame of a small chart. `children` are drawn in a box of 100 by 100 stretched over the plot: give every stroke
 * `vectorEffect="non-scaling-stroke"`. Dots and text belong in `over`, where nothing is stretched.
 */
export function Plot({ label, levels, stops, bind, over, className, axis = "w-9", children }: {
  label: string
  levels: Level[]
  stops: Stop[]
  bind: ReturnType<typeof useReading>["bind"]
  over?: React.ReactNode
  /** The plot's height. */
  className?: string
  /** Room for the values on the right. */
  axis?: string
  children: React.ReactNode
}) {
  return (
    <div className="grid grid-cols-[minmax(0,1fr)_auto] text-[0.625rem] text-muted-foreground tabular-nums">
      <div {...bind} aria-label={label} className={cn("relative touch-pan-y rounded-md outline-none focus-visible:ring-2 focus-visible:ring-ring", className)}>
        {levels.map((l) => <span key={l.text} aria-hidden className={cn("absolute inset-x-0 h-px", l.strong ? "bg-foreground/30" : "bg-border")} style={{ top: `${l.at}%` }} />)}
        <svg aria-hidden viewBox="0 0 100 100" preserveAspectRatio="none" className="absolute inset-0 size-full overflow-visible">{children}</svg>
        {over}
      </div>
      <div aria-hidden className={cn("relative", axis)}>
        {levels.map((l) => <span key={l.text} className="absolute left-1.5 -translate-y-1/2 leading-none" style={{ top: `${l.at}%` }}>{l.text}</span>)}
      </div>
      <div aria-hidden className="relative mt-1 h-3.5">
        {stops.map((s) => <span key={s.text} className={cn("absolute whitespace-nowrap", PUT[s.align ?? "middle"], s.spare && "max-sm:hidden")} style={{ left: `${s.at}%` }}>{s.text}</span>)}
      </div>
    </div>
  )
}

/** A mark at a point of the plot, in percent from its top left corner. */
export function Dot({ x, y, className }: { x: number; y: number; className?: string }) {
  return <span aria-hidden className={cn("pointer-events-none absolute size-2 -translate-1/2 rounded-full ring-2", className)} style={{ left: `${x}%`, top: `${y}%` }} />
}

/** Round steps that cover a range with about four lines. */
export function stepsOf(low: number, high: number, about = 4): number[] {
  const rough = (high - low) / about, power = 10 ** Math.floor(Math.log10(rough)), step = [1, 2, 5, 10].map((m) => m * power).find((s) => s >= rough)!
  const first = Math.ceil(low / step)
  return Array.from({ length: Math.floor(high / step) - first + 1 }, (_, i) => (first + i) * step)
}
