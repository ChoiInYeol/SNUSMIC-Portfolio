"use client"

import { Button } from "@workspace/ui/components/button"
import { Table, TableBody, TableCaption, TableCell, TableHeader, TableRow, TableHead } from "@workspace/ui/components/table"
import { Toggle } from "@workspace/ui/components/toggle"
import { cn } from "@workspace/ui/lib/utils"
import { useState } from "react"

import { IndustryLink } from "@/components/market/industry-link"
import { useFilters } from "@/components/reports/filters"
import { Interval, Scale, type Domain } from "@/components/reports/interval"
import { SortHead } from "@/components/sort-head"
import { Signed } from "@/components/signed"
import { direction, num, pct } from "@/lib/format"
import { useOrder } from "@/lib/query"
import { industryKey } from "@/lib/report-filter"
import type { IndustryScore } from "@/lib/report-industries"

const RATE: Domain = [0, 100], CHANGE: Domain = [-100, 100]
const SORTS: Record<string, (i: IndustryScore) => number | null> = {
  hit: (i) => i.hit?.mid ?? null, return: (i) => i.change?.mid ?? null, year: (i) => i.year, count: (i) => i.reports,
}
const KEYS = Object.keys(SORTS)
const FIRST = 10, THIN = 10 // rows shown at first; reports below which a dot is hollow

/** Where the clubs were right: each industry's hit rate and median return, with how sure one can be of them. */
export function IndustryScores({ rows, few, average, caption }: {
  rows: IndustryScore[]
  /** Below this many reports an industry is a small sample and stays out until asked for. */
  few: number
  /** The hit rate of all these reports. */
  average: number | null
  caption: string
}) {
  const { key: by, turned, press } = useOrder("by", KEYS, "hit"), value = SORTS[by]!
  const [, setFilters] = useFilters()
  const [all, setAll] = useState(false)
  const [small, setSmall] = useState(false)
  const kept = rows.filter((i) => small || i.reports >= few).sort((a, b) => {
    const x = value(a), y = value(b)
    return x === null ? 1 : y === null ? -1 : (turned ? x - y : y - x) || b.reports - a.reports
  })
  const shown = all || small ? kept : kept.slice(0, FIRST), large = rows.filter((i) => i.reports >= few).length, years = rows.some((i) => i.year !== null)
  const head = (label: string, key: string, className?: string, children?: React.ReactNode, detail?: string) => (
    <SortHead label={label} detail={detail} desc={by === key ? !turned : null} onSort={() => press(key)} className={className}>{children}</SortHead>
  )
  /** Puts the industry in the filters and goes to the list, for the keyboard too. */
  function open(i: IndustryScore) {
    setFilters(i.name ? { industry: industryKey(i.market, i.name), market: null } : { market: i.market, industry: null })
    // Pages left behind stay in the document, hidden: take the list of this one.
    const list = [...document.querySelectorAll("#reports")].find((e) => e.checkVisibility()), title = list?.querySelector<HTMLElement>("#reports-title")
    title?.setAttribute("tabindex", "-1")
    title?.focus({ preventScroll: true })
    list?.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" })
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="rounded-xl border">
        <Table className="table-fixed">
          <TableCaption className="sr-only">{caption}</TableCaption>
          <TableHeader>
            <TableRow className="align-top [&>th]:h-auto [&>th]:py-2">
              <TableHead scope="col" className="w-30 md:w-48">업종</TableHead>
              {head("리포트", "count", "hidden w-20 md:table-cell")}
              {head("목표가 도달률", "hit", "text-left", <Scale domain={RATE} ticks={[0, 100]} format={(v) => pct(v, 0, false)} mark={average === null ? undefined : { value: average, label: `평균 ${pct(average, 0, false)}` }} className="me-11 mt-0.5" />)}
              {head("현재 수익률 (가운데 값)", "return", "hidden text-left md:table-cell", <Scale domain={CHANGE} ticks={[-100, 100]} format={(v) => pct(v, 0)} mark={{ value: 0, label: "0%" }} className="me-16 mt-0.5" />)}
              {head("현재 수익률", "return", "w-25 md:hidden", undefined, "가운데 값")}
              {years && head("1년 뒤 수익률", "year", "hidden w-28 md:table-cell", undefined, "가운데 값")}
            </TableRow>
          </TableHeader>
          <TableBody>
            {shown.map((i) => {
              const thin = i.reports < THIN, tone = direction(i.change?.mid)
              const count = <button type="button" onClick={() => open(i)} className="tap-area rounded-xs tabular-nums underline-offset-4 outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring">{num(i.reports)}건<span className="sr-only"> 목록 보기</span></button>
              return (
                <TableRow key={industryKey(i.market, i.name ?? "")} className={cn("h-9", i.reports < few && "text-muted-foreground")}>
                  <th scope="row" className="p-2 text-left font-medium [overflow-wrap:anywhere]">
                    {i.name ? <IndustryLink market={i.market} name={i.name} /> : "미국 종목 전체"}
                    {i.name && i.market === "US" && <span className="ms-1.5 text-[0.625rem] font-normal text-muted-foreground">미국</span>}
                    <span className="block text-[0.6875rem] font-normal text-muted-foreground md:hidden">{count}</span>
                  </th>
                  <TableCell className="hidden text-right md:table-cell">{count}</TableCell>
                  <TableCell className="h-9 px-2 py-0">
                    <span className="flex h-full items-center"><Interval span={i.hit} domain={RATE} mark={average} hollow={thin} /><Number wide="w-11">{i.hit ? pct(i.hit.mid, 0, false) : "–"}</Number></span>
                    {i.hit?.range && <span className="sr-only">실제로는 {pct(i.hit.range[0], 0, false)}에서 {pct(i.hit.range[1], 0, false)} 사이일 수 있음</span>}
                  </TableCell>
                  <TableCell className="hidden h-9 px-2 py-0 md:table-cell">
                    <span className="flex h-full items-center"><Interval span={i.change} domain={CHANGE} mark={0} tone={tone === "flat" ? "plain" : tone} hollow={thin} /><Number wide="w-16"><Signed value={i.change?.mid} /></Number></span>
                  </TableCell>
                  <TableCell className="text-right md:hidden"><Signed value={i.change?.mid} /></TableCell>
                  {years && <TableCell className="hidden text-right md:table-cell"><Signed value={i.year} /></TableCell>}
                </TableRow>
              )
            })}
          </TableBody>
        </Table>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        {!small && large > FIRST && <Button variant="outline" size="sm" aria-expanded={all} onClick={() => setAll(!all)}>{all ? "접기" : `업종 ${large}개 모두 보기`}</Button>}
        {rows.length > large && <Toggle variant="outline" size="sm" className="h-6 rounded-full px-2 text-xs/relaxed" pressed={small} onPressedChange={setSmall}>리포트 {few}건 미만 업종도 보기 ({rows.length - large}개)</Toggle>}
      </div>
    </div>
  )
}

const Number = ({ wide, children }: { wide: string; children: React.ReactNode }) => <span className={cn("shrink-0 text-right font-medium tabular-nums", wide)}>{children}</span>
