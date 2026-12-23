"use client"

import { useCallback, useMemo, useRef, useState } from "react"

import { rangesFor, startOf, type RangeKey } from "@/lib/ranges"

/** What a drawn chart can be told to do. `show` glides there unless told to jump, as under a slider. */
export type Handle = {
  show: (from: number, to: number, jump?: boolean) => void
  point: (index: number | null) => void
  /** The plot as it is, and how many of its pixels make one on the page. */
  picture: () => { canvas: HTMLCanvasElement; ratio: number }
}

/**
 * The days a chart shows and the one under the pointer. The plot, its range buttons, a readout and a page's own controls
 * share one, so whichever moves, all of them follow.
 */
export function useTimeline(dates: string[], initial: RangeKey = "ALL") {
  const last = dates.length - 1
  const offered = useMemo(() => rangesFor(dates), [dates])
  const starts = useMemo(() => new Map(offered.map((key) => [key, startOf(dates, key)])), [dates, offered])
  const [view, setView] = useState(() => ({ from: starts.get(initial) ?? 0, to: last }))
  const [point, setPoint] = useState<number | null>(null)
  /** Width of the drawn days without the axis beside them, so that a control below can line up with them. */
  const [width, setWidth] = useState<number | null>(null)
  const chart = useRef<Handle | null>(null)

  /** What the plot reports while the reader drags it. */
  const moved = useCallback((from: number, to: number) => setView((v) => (v.from === from && v.to === to ? v : { from, to })), [])
  /** At least two days, and none past the ends: an address can ask for anything. */
  const show = useCallback((from: number, to = last, jump = false) => {
    const a = Math.max(0, Math.min(from, last - 1)), b = Math.max(a + 1, Math.min(to, last))
    moved(a, b)
    chart.current?.show(a, b, jump)
  }, [last, moved])
  const range = view.to === last ? offered.find((key) => starts.get(key) === view.from) ?? null : null

  return { dates, last, offered, starts, view, range, point, setPoint, at: Math.min(point ?? view.to, last), width, setWidth, show, moved, chart }
}
export type Timeline = ReturnType<typeof useTimeline>
