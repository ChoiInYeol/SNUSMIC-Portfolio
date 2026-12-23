"use client"

import { useState } from "react"

import { pct } from "@/lib/format"

/**
 * Every trade as a bar, best first, on one straight scale: what a few large winners made stands beside everything else.
 * The line above is the readout, as in the charts over time. `read` tells about the trade at a place in the order.
 */
export function Skyline({ returns, best, read }: { returns: number[]; best: number; read: (index: number) => string | null }) {
  const [at, setAt] = useState<number | null>(null), [spoken, setSpoken] = useState(false)
  const n = returns.length, top = Math.max(returns[0]!, 0), bottom = Math.min(returns[n - 1]!, 0), y = (value: number) => ((top - value) / (top - bottom || 1)) * 100
  const gap = n > 150 ? 0 : 0.2, wins = returns.filter((r) => r > 0).length
  const bars = (from: number, to: number) => returns.slice(from, to).map((r, i) => `M${from + i + gap / 2} ${y(0)}V${y(r)}h${1 - gap}V${y(0)}z`).join("")

  function onKey(event: React.KeyboardEvent) {
    const step = { ArrowLeft: -1, ArrowRight: 1, PageUp: -10, PageDown: 10 }[event.key]
    const next = event.key === "Home" ? 0 : event.key === "End" ? n - 1 : event.key === "Escape" ? null : step ? Math.min(Math.max((at ?? -1) + step, 0), n - 1) : undefined
    if (next === undefined) return
    event.preventDefault()
    setSpoken(true)
    setAt(next)
  }

  function follow(event: React.PointerEvent) {
    const box = event.currentTarget.getBoundingClientRect()
    setAt(Math.min(n - 1, Math.max(0, Math.floor(((event.clientX - box.left) / box.width) * n))))
  }

  const text = at !== null && at < n ? (read(at) ?? pct(returns[at])) : null
  return (
    <figure className="flex flex-col gap-2">
      <figcaption className="flex min-h-5 flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground tabular-nums" aria-live={spoken ? "polite" : "off"}>
        {text ? <span className="text-foreground">{at! + 1}위 {text}</span> : (
          <>
            <span className="flex items-center gap-1.5"><span aria-hidden className="size-2 rounded-xs bg-up" />수익률 상위 {best}건</span>
            <span className="flex items-center gap-1.5"><span aria-hidden className="size-2 rounded-xs bg-up/45" />이익</span>
            <span className="flex items-center gap-1.5"><span aria-hidden className="size-2 rounded-xs bg-down/70" />손실</span>
          </>
        )}
      </figcaption>
      <div className="grid grid-cols-[minmax(0,1fr)_2.75rem] gap-2">
        <div
          role="img" tabIndex={0} onKeyDown={onKey} onBlur={() => { setSpoken(false); setAt(null) }} onPointerLeave={() => setAt(null)}
          onPointerDown={follow} onPointerMove={follow}
          aria-label={`매매 ${n}건을 수익률이 높은 순서로 세운 막대. 최고 ${pct(returns[0])}, 최저 ${pct(returns[n - 1])}, 이익 ${wins}건, 손실 ${n - wins}건. 화살표 키로 한 건씩 봅니다.`}
          className="h-40 touch-pan-y rounded-lg outline-none focus-visible:ring-2 focus-visible:ring-ring sm:h-48"
        >
          <svg aria-hidden viewBox={`0 0 ${n} 100`} preserveAspectRatio="none" className="size-full">
            {at !== null && <rect x={at} y={0} width={1} height={100} className="fill-foreground/15" />}
            <path d={bars(0, best)} className="fill-up" />
            <path d={bars(best, wins)} className="fill-up/45" />
            <path d={bars(Math.max(wins, best), n)} className="fill-down/70" />
            <line x1={0} x2={n} y1={y(0)} y2={y(0)} className="stroke-foreground/40" vectorEffect="non-scaling-stroke" />
          </svg>
        </div>
        <div aria-hidden className="relative -my-1.5 text-xs leading-3 text-muted-foreground tabular-nums">
          {[top, 0, bottom].filter((v, i) => i === 1 || v !== 0).map((v) => <span key={v} className="absolute" style={{ top: `calc(${y(v)}% - ${(y(v) / 100) * 12}px)` }}>{pct(v, 0)}</span>)}
        </div>
      </div>
    </figure>
  )
}
