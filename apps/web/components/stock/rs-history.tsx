"use client"

import { useId, useState } from "react"

import { date } from "@/lib/format"

const STRONG = 70 // the least a share should have to count as stronger than its market

/** RS of every week of the past year. The part above 70 is drawn in the main colour, so strong stretches read at a glance. */
export function RsHistory({ name, weeks, values }: { name: string; weeks: string[]; values: number[] }) {
  const [point, setPoint] = useState<number | null>(null), id = useId()
  const ranked = values.filter((v) => v > 0), last = values.length - 1, at = point ?? last
  const strong = ranked.filter((v) => v >= STRONG).length
  const x = (i: number) => (i / last) * 100, y = (v: number) => 100 - v
  // A week without a rank breaks the line.
  const runs = values.reduce<string[][]>((out, v, i) => {
    if (v === 0) out.push([])
    else out.at(-1)!.push(`${x(i).toFixed(2)},${y(v)}`)
    return out
  }, [[]]).filter((run) => run.length > 1)
  const lines = runs.map((run, i) => <polyline key={i} points={run.join(" ")} fill="none" strokeLinejoin="round" strokeLinecap="round" vectorEffect="non-scaling-stroke" />)
  const move = (to: number) => setPoint(Math.min(last, Math.max(0, to)))

  return (
    <figure className="flex flex-col gap-2">
      <figcaption className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 text-xs text-muted-foreground">
        <span className="tabular-nums" aria-live="polite">{date(weeks[at])} <span className="ms-1 text-sm font-semibold text-foreground">RS {values[at] || "–"}</span></span>
        <span>최근 {ranked.length}주 중 {strong}주가 RS 70 이상</span>
      </figcaption>
      <div
        role="img" tabIndex={0} aria-label={`${name}의 지난 1년 RS. 최근 ${ranked.length}주 중 ${strong}주가 70 이상, 최고 ${Math.max(...ranked)}, 최저 ${Math.min(...ranked)}, ${date(weeks[last])} ${values[last] || "없음"}. 화살표 키로 날짜를 옮깁니다.`}
        onPointerMove={(e) => { const box = e.currentTarget.getBoundingClientRect(); move(Math.round(((e.clientX - box.left) / box.width) * last)) }}
        onPointerLeave={() => setPoint(null)} onBlur={() => setPoint(null)}
        onKeyDown={(e) => { const step = { ArrowLeft: -1, ArrowRight: 1 }[e.key]; if (step) { e.preventDefault(); move(at + step) } }}
        className="relative me-5 h-32 touch-pan-y rounded-sm outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        <svg aria-hidden viewBox="0 0 100 100" preserveAspectRatio="none" className="absolute inset-0 size-full overflow-visible">
          <defs>
            <clipPath id={`${id}s`}><rect x="-2" y="-4" width="104" height={y(STRONG) + 4} /></clipPath>
            <clipPath id={`${id}w`}><rect x="-2" y={y(STRONG)} width="104" height={STRONG + 4} /></clipPath>
          </defs>
          <rect x="0" y="0" width="100" height={y(STRONG)} className="fill-accent/60" />
          {[STRONG, 0].map((v) => <line key={v} x1="0" x2="100" y1={y(v)} y2={y(v)} className="stroke-border" vectorEffect="non-scaling-stroke" />)}
          <g clipPath={`url(#${id}w)`} className="stroke-chart-muted" strokeWidth="1.5">{lines}</g>
          <g clipPath={`url(#${id}s)`} className="stroke-primary" strokeWidth="2">{lines}</g>
        </svg>
        <span aria-hidden className="absolute start-full ms-2 -translate-y-1/2 text-[0.65rem] leading-none text-muted-foreground tabular-nums" style={{ top: `${y(STRONG)}%` }}>70</span>
        {point != null && <span aria-hidden className="absolute inset-y-0 w-px bg-muted-foreground/50" style={{ left: `${x(at)}%` }} />}
        {values[at]! > 0 && <span aria-hidden className={`absolute size-2.5 -translate-1/2 rounded-full ring-2 ring-background ${values[at]! >= STRONG ? "bg-primary" : "bg-chart-muted"}`} style={{ left: `${x(at)}%`, top: `${y(values[at]!)}%` }} />}
      </div>
      <p aria-hidden className="me-5 flex justify-between text-[0.65rem] text-muted-foreground tabular-nums"><span>{date(weeks[0])}</span><span>{date(weeks[last])}</span></p>
    </figure>
  )
}
