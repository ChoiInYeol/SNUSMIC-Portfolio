"use client"

import { cn } from "@workspace/ui/lib/utils"
import { useEffect, useId, useMemo, useRef } from "react"

import { Dot, Plot, useReading } from "@/components/reports/plot"
import { Signed } from "@/components/signed"
import { isoOf, multiples, type CallPath } from "@/lib/call-path"
import { date, pct, times } from "@/lib/format"

/** The line takes the wall's temperature at its height: cold below the publication price, gold from four times. */
const HEAT: [multiple: number, token: string][] = [[11, "ten"], [9, "multi"], [4.4, "multi"], [3.7, "double"], [2.2, "double"], [1.85, "winner"], [1.01, "winner"], [0.99, "wrecked"]]
const level = (multiple: number) => (multiple === 1 ? "0%" : multiple > 1 ? `${multiple}배` : pct((multiple - 1) * 100, 0))

/** A share's price around one report on a log scale, so a doubling is as tall anywhere. */
export function CallChart({ path, upside, name, className }: { path: CallPath; upside: number | null; name: string; className?: string }) {
  const { day, change, start, hit, peak, high } = path
  const id = useId(), line = useRef<SVGGElement>(null), last = day.length - 1

  const { x, y, before, after, levels, years } = useMemo(() => {
    const values = upside == null ? change : [...change, upside], low = Math.min(...values, -4), top = Math.max(...values, high, 8)
    const floor = Math.log(1 + low / 100), span = Math.log(1 + top / 100) - floor, first = day[0]!, days = day.at(-1)! - first || 1
    const x = (i: number) => ((day[i]! - first) / days) * 100
    const y = (value: number) => 96 - ((Math.log(1 + value / 100) - floor) / span) * 90
    const draw = (from: number, to: number) => change.slice(from, to + 1).map((v, k) => `${k ? "L" : "M"}${x(from + k).toFixed(2)} ${y(v).toFixed(2)}`).join("")
    const from = Number(isoOf(day[start]!).slice(0, 4)) + 1, until = Number(isoOf(day.at(-1)!).slice(0, 4))
    const years = Array.from({ length: Math.max(0, until - from + 1) }, (_, k) => ({ text: String(from + k), at: ((Date.UTC(from + k, 0, 1) / 86_400_000 - first) / days) * 100 }))
    const levels = multiples(low, top).map((m) => ({ at: y((m - 1) * 100), text: level(m), strong: m === 1 }))
    return { x, y, before: draw(0, start), after: draw(start, day.length - 1), levels, years }
  }, [day, change, start, high, upside])

  const { at: read, live, bind } = useReading({
    last, step: 5, leap: 60, home: start,
    find: (share) => { const wanted = day[0]! + share * (day[last]! - day[0]!), i = day.findIndex((d) => d >= wanted); return i < 0 ? last : i },
  })
  const at = read ?? last

  // The price is drawn from the publication on, once: it is the story of the card.
  useEffect(() => {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return
    line.current?.animate({ clipPath: [`inset(-10% ${100 - x(start)}% -10% 0)`, "inset(-10% 0 -10% 0)"] }, { duration: 900, easing: "cubic-bezier(.3,.1,.2,1)" })
  }, [x, start])

  return (
    <figure className={cn("flex min-w-0 flex-col gap-1", className)}>
      <figcaption className="flex flex-wrap items-baseline justify-between gap-x-3 text-[0.6875rem] text-muted-foreground tabular-nums">
        <span aria-live={live}>{date(isoOf(day[at]!))} <Signed value={change[at]} className="font-semibold" /></span>
        <span>발간일 종가 대비, 로그 눈금</span>
      </figcaption>
      <Plot
        label={`${name} 발간 후 주가. 24개월 최고 ${pct(high)}, ${date(isoOf(day[last]!))} ${pct(change[last])}. 화살표 키로 날짜를 옮깁니다.`}
        levels={levels} bind={bind} className="h-32 sm:h-36"
        stops={[
          { text: `발간 ${date(isoOf(day[start]!))}`, at: x(start), align: x(start) > 60 ? "end" : "start" },
          ...years.filter((t) => t.at > x(start) + (years.length > 5 ? 16 : 20) && t.at < 97),
        ]}
        over={
          <>
            {upside != null && hit != null && <Dot x={x(hit)} y={y(upside)} className="bg-stage ring-foreground" />}
            {high > 0 && <Dot x={x(peak)} y={y(high)} className="bg-foreground ring-stage" />}
            <Dot x={x(at)} y={y(change[at]!)} className="size-2.5 bg-foreground ring-stage" />
            {high >= 10 && read == null && <Note x={x(peak)} y={y(high)}>24개월 최고 {high >= 100 ? times(high) : pct(high, 0)}</Note>}
          </>
        }
      >
        <defs>
          <linearGradient id={id} gradientUnits="userSpaceOnUse" x1="0" x2="0" y1="0" y2="100">
            {HEAT.map(([multiple, token]) => <stop key={multiple} offset={Math.min(1, Math.max(0, y((multiple - 1) * 100) / 100))} stopColor={`var(--verdict-${token})`} />)}
          </linearGradient>
        </defs>
        <line x1={x(start)} x2={x(start)} y1="0" y2="100" stroke="var(--muted-foreground)" strokeOpacity="0.5" vectorEffect="non-scaling-stroke" />
        {upside != null && <line x1={x(start)} x2="100" y1={y(upside)} y2={y(upside)} stroke="var(--foreground)" strokeOpacity="0.75" strokeDasharray="4 4" vectorEffect="non-scaling-stroke" />}
        <g ref={line} fill="none" strokeLinejoin="round" strokeLinecap="round">
          <path d={before} stroke="var(--muted-foreground)" strokeOpacity="0.55" strokeWidth="1.25" vectorEffect="non-scaling-stroke" />
          <path d={after} stroke={`url(#${id})`} strokeWidth="2" vectorEffect="non-scaling-stroke" />
        </g>
        {read != null && <line x1={x(read)} x2={x(read)} y1="0" y2="100" stroke="var(--foreground)" strokeOpacity="0.4" vectorEffect="non-scaling-stroke" />}
      </Plot>
    </figure>
  )
}

/** Written above its point, or below when the point is at the top; kept inside the plot. */
function Note({ x, y, children }: { x: number; y: number; children: React.ReactNode }) {
  const side = x > 82 ? { right: `${100 - x}%` } : x < 18 ? { left: `${x}%` } : { left: `${x}%`, translate: "-50%" }
  return (
    <span aria-hidden className="pointer-events-none absolute text-[0.6875rem] font-semibold whitespace-nowrap text-foreground [text-shadow:0_0_4px_var(--stage),0_0_8px_var(--stage)]" style={{ ...side, ...(y > 20 ? { bottom: `calc(${100 - y}% + 7px)` } : { top: `calc(${y}% + 7px)` }) }}>
      {children}
    </span>
  )
}
