"use client"

import { cn } from "@workspace/ui/lib/utils"
import Link from "next/link"

import { ChartTabs } from "@/components/reports/chart-tabs"
import { Plot, useReading } from "@/components/reports/plot"
import type { YearScore } from "@/lib/club-scores"
import { num, pct } from "@/lib/format"

type Panel = { key: string; label: string; years: YearScore[] }
const FEW = 10 // reports in a year below which its rate says little
const LEVELS = [100, 50, 0].map((v) => ({ at: 96 - v * 0.92, text: `${v}%`, strong: v === 0 })), y = (rate: number) => 96 - rate * 0.92
const rate = (s: YearScore) => (s.hits / s.n) * 100

/** Hit rates by year of publication, one small chart per club over the line of all clubs. */
export function YearPanels({ panels, all, caption, name = "학회", table, className }: {
  panels: Panel[]
  all: YearScore[]
  caption: string
  /** What the coloured line is. */
  name?: string
  /** A fuller table than the hit rates drawn. */
  table?: Pick<React.ComponentProps<typeof ChartTabs>, "head" | "rows">
  className?: string
}) {
  const years = all.map((s) => s.year)
  return (
    <ChartTabs
      title={
        <ul className="flex flex-wrap gap-x-3 gap-y-1 text-[0.6875rem] text-muted-foreground" aria-label="범례">
          <li className="flex items-center gap-1.5"><span aria-hidden className="size-2 rounded-full bg-chart-1" />{name}</li>
          <li className="flex items-center gap-1.5"><span aria-hidden className="size-2 rounded-full border-[1.5px] border-chart-1" />리포트 {FEW}건 미만</li>
          <li className="flex items-center gap-1.5"><span aria-hidden className="h-0.5 w-3.5 rounded-full bg-chart-muted" />전체 학회 평균</li>
        </ul>
      }
      caption={caption} head={table?.head ?? ["학회", ...years.map(String)]}
      rows={table?.rows ?? [...panels, { key: "all", label: "전체 학회", years: all }].map((p) => [p.label, ...years.map((year) => { const s = p.years.find((s) => s.year === year); return s?.n ? `${pct(rate(s), 0, false)} (${s.n}건)` : "–" })] satisfies [string, ...string[]])}
    >
      <div className={cn("grid gap-x-6 gap-y-5", className)}>{panels.map((p) => <YearPanel key={p.key} panel={p} all={all} linked={panels.length > 1} />)}</div>
    </ChartTabs>
  )
}

function YearPanel({ panel, all, linked }: { panel: Panel; all: YearScore[]; linked: boolean }) {
  const last = all.length - 1, x = (i: number) => (last ? 3 + (i / last) * 94 : 50), at = (year: number) => all.findIndex((s) => s.year === year)
  const mine = panel.years.filter((s) => s.n > 0), line = (scores: YearScore[]) => scores.map((s, k) => `${k ? "L" : "M"}${x(at(s.year)).toFixed(2)} ${y(rate(s)).toFixed(2)}`).join("")
  const { at: read, live, bind } = useReading({ last, leap: 3, find: (share) => Math.round(((share * 100 - 3) / 94) * last) })
  const year = read === null ? null : all[read]!, own = year && mine.find((s) => s.year === year.year), n = mine.reduce((sum, s) => sum + s.n, 0)
  return (
    <figure className="flex min-w-0 flex-col gap-1.5">
      <figcaption className="flex flex-wrap items-baseline justify-between gap-x-2 text-xs">
        <span className="font-medium">{linked ? <Link href={`/clubs/${panel.key}`} className="tap-area underline-offset-4 hover:underline">{panel.label}</Link> : panel.label}</span>
        <span aria-live={live} className="text-[0.6875rem] text-muted-foreground tabular-nums">
          {year ? <>{year.year}년 {own ? <><b className="font-semibold text-foreground">{pct(rate(own), 0, false)}</b> ({num(own.n)}건)</> : "리포트 없음"}, 전체 {pct(rate(year), 0, false)}</> : `리포트 ${num(n)}건`}
        </span>
      </figcaption>
      <Plot
        label={`${panel.label}${linked ? " 연도별 목표가 도달률" : ""}. ${mine.map((s) => `${s.year}년 ${pct(rate(s), 0, false)}`).join(", ")}. 화살표 키로 연도를 옮깁니다.`}
        levels={LEVELS} bind={bind} className="h-28" axis="w-8"
        stops={all.map((s, i) => ({ at: x(i), text: `'${String(s.year).slice(2)}`, spare: (last - i) % 2 === 1 }))}
        over={mine.map((s) => <span key={s.year} aria-hidden className={cn("pointer-events-none absolute size-2 -translate-1/2 rounded-full ring-2 ring-background", s.n < FEW ? "border-[1.5px] border-chart-1 bg-background" : "bg-chart-1", year?.year === s.year && "size-2.5")} style={{ left: `${x(at(s.year))}%`, top: `${y(rate(s))}%` }} />)}
      >
        {read !== null && <line x1={x(read)} x2={x(read)} y1="0" y2="100" stroke="var(--foreground)" strokeOpacity="0.25" vectorEffect="non-scaling-stroke" />}
        <path d={line(all)} fill="none" stroke="var(--chart-muted)" strokeWidth="1.5" vectorEffect="non-scaling-stroke" />
        <path d={line(mine)} fill="none" stroke="var(--chart-1)" strokeWidth="2" strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
      </Plot>
    </figure>
  )
}
