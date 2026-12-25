"use client"

import { cn } from "@workspace/ui/lib/utils"
import { useState } from "react"

import { Signed } from "@/components/signed"
import { pct } from "@/lib/format"

/** One combination's difference to the KOSPI year by year. A bar longer than the scale is cut and carries its number. */
export function YearBars({ years, index, gaps, full, at, onPick }: {
  years: number[]
  /** The KOSPI's own return in each year. */
  index: number[]
  gaps: number[]
  full: number
  /** The year the map shows, if it shows one. */
  at: number | null
  onPick: (at: number) => void
}) {
  const [over, setOver] = useState<number | null>(null), read = over ?? at
  return (
    <figure className="flex flex-col gap-1.5">
      <figcaption className="flex min-h-8 items-baseline justify-between gap-3">
        <span className="font-medium">연도별 코스피와의 차이</span>
        <span className="text-right text-[0.6875rem] leading-tight text-muted-foreground tabular-nums">{read === null ? `${gaps.length}년 중 ${gaps.filter((g) => g > 0).length}년 높음` : <><b className="font-semibold text-foreground">{years[read]}년 <Signed value={gaps[read]} points /></b><br />이 조합 {pct(index[read]! + gaps[read]!)}, 코스피 {pct(index[read])}</>}</span>
      </figcaption>
      <div role="img" aria-label={years.map((year, i) => `${year}년 ${pct(gaps[i])}p`).join(", ")} className="flex h-28 touch-pan-y" onPointerLeave={() => setOver(null)}>
        {years.map((year, i) => {
          const gap = gaps[i]!, long = Math.abs(gap) > full, up = gap > 0
          return (
            <span key={year} onPointerEnter={() => setOver(i)} onPointerDown={() => setOver(i)} onClick={() => onPick(i)} className={cn("relative flex-1 cursor-pointer rounded-[4px]", read === i && "bg-muted")}>
              <span className="absolute inset-x-0 top-1/2 h-px bg-muted-foreground/60" />
              <span className={cn("absolute inset-x-[18%] transition-[height] duration-200 motion-reduce:transition-none", up ? "bottom-1/2 rounded-t-[3px] bg-up/75" : "top-1/2 rounded-b-[3px] bg-down/75", long && "[mask-image:linear-gradient(to_top,black_78%,transparent_78%_84%,black_84%)]", long && !up && "[mask-image:linear-gradient(to_bottom,black_78%,transparent_78%_84%,black_84%)]")} style={{ height: `${Math.min(1, Math.abs(gap) / full) * 40}%` }} />
              {long && <span className={cn("absolute left-1/2 -translate-x-1/2 text-[0.625rem] leading-none tabular-nums", up ? "top-0" : "bottom-0")}>{pct(Math.abs(gap), 0, false).replace("%", "")}</span>}
            </span>
          )
        })}
      </div>
      <div aria-hidden className="flex text-[0.6875rem] text-muted-foreground tabular-nums">
        {years.map((year) => <span key={year} className="relative h-3.5 flex-1">{year % 5 === 0 && <span className="absolute left-1/2 -translate-x-1/2">{year}</span>}</span>)}
      </div>
    </figure>
  )
}
