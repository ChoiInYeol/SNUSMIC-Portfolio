"use client"

import { SegmentedControl, SegmentedControlItem } from "@workspace/ui/components/segmented-control"
import { Table, TableBody, TableCaption, TableCell, TableHeader, TableRow } from "@workspace/ui/components/table"
import { cn } from "@workspace/ui/lib/utils"
import Link from "next/link"

import { Interval, Scale, type Domain } from "@/components/reports/interval"
import { SortHead } from "@/components/sort-head"
import { Spectrum } from "@/components/reports/spectrum"
import { useGlide } from "@/components/reports/use-glide"
import { Signed } from "@/components/signed"
import { doubledShare, verdictOf, type ClubScore } from "@/lib/club-scores"
import { num, pct } from "@/lib/format"
import type { Span } from "@/lib/intervals"
import { useOrder } from "@/lib/query"

export type ClubRow = ClubScore & { year: number | null }

const lead = (c: ClubRow) => (c.hit && c.usual !== null ? c.hit.mid - c.usual : null)
const SORTS: Record<string, { label: string; value: (c: ClubRow) => number | null }> = {
  lead: { label: "같은 해 대비", value: lead }, hit: { label: "목표가 도달률", value: (c) => c.hit?.mid ?? null }, double: { label: "2배 이상", value: (c) => doubledShare(c.results) },
  index: { label: "지수 상회", value: (c) => c.beat?.mid ?? null }, return: { label: "수익률", value: (c) => c.change?.mid ?? null }, year: { label: "1년 수익률", value: (c) => c.year }, count: { label: "학회", value: (c) => c.reports },
}
const KEYS = Object.keys(SORTS)
const SAY = { 1: "뚜렷이 높음", 0: "오차 범위 안", [-1]: "뚜렷이 낮음" }

const MEDIAN = <span className="mt-0.5 block h-3.5 pe-4 text-[0.625rem] font-normal text-muted-foreground">중앙값</span>

/** A scale that holds every interval, in steps of ten. */
function domainOf(spans: (Span | null)[]): Domain {
  const ends = spans.flatMap((s) => (s ? s.range ?? [s.mid] : []))
  return [Math.max(0, Math.floor(Math.min(...ends) / 10) * 10), Math.min(100, Math.ceil(Math.max(...ends) / 10) * 10)]
}

/** The clubs side by side: what became of their reports, and how sure one can be that one is better than another. */
export function ClubTable({ clubs }: { clubs: ClubRow[] }) {
  const { key: by, turned, press, pick } = useOrder("sort", KEYS, "lead"), { value } = SORTS[by]!
  const rows = [...clubs].sort((a, b) => ((value(b) ?? -Infinity) - (value(a) ?? -Infinity)) * (turned ? -1 : 1))
  const order = rows.map((c) => c.key).join(), table = useGlide<HTMLTableSectionElement>(order), cards = useGlide<HTMLUListElement>(order)
  const hits = domainOf(clubs.map((c) => c.hit)), beats = domainOf(clubs.map((c) => c.beat))
  const head = (key: string, className?: string, children?: React.ReactNode) => (
    <SortHead label={SORTS[key]!.label} desc={by === key ? !turned : null} onSort={() => press(key)} className={className}>{children}</SortHead>
  )
  const scale = (domain: Domain, className?: string) => <Scale domain={domain} ticks={domain} format={(v) => pct(v, 0, false)} className={className} />
  const rate = (span: Span | null, domain: Domain, tick?: number | null) => (
    <span className="flex h-full items-center gap-2">
      <Interval span={span} domain={domain} tick={tick} /><span className="w-9 shrink-0 text-right font-medium tabular-nums">{pct(span?.mid, 0, false)}</span>
      {span?.range && <span className="sr-only">95% 구간 {pct(span.range[0], 0, false)}에서 {pct(span.range[1], 0, false)}{tick != null && `, 같은 해 평균 ${pct(tick, 0, false)}`}</span>}
    </span>
  )
  const against = (c: ClubRow) => {
    const verdict = verdictOf(c)
    return <><Signed value={lead(c)} className={cn("font-medium", !verdict && "text-foreground")} />p<span className="block text-[0.6875rem] text-muted-foreground max-md:ms-1.5 max-md:inline">{SAY[verdict]}</span></>
  }

  return (
    <>
      <div className="hidden rounded-xl border md:block">
        <Table className="table-fixed">
          <TableCaption className="sr-only">학회별 매수 리포트 성적</TableCaption>
          <TableHeader>
            <TableRow className="align-top [&>th]:h-auto [&>th]:py-2">
              {head("count", "w-30 text-left", <span className="mt-0.5 block h-3.5 text-[0.625rem] font-normal text-muted-foreground">리포트 수</span>)}
              {head("double", "text-left")}
              {head("hit", "text-left", scale(hits, "me-11 mt-0.5"))}
              {head("lead", "w-26")}
              {head("index", "w-[19%] text-left", scale(beats, "me-11 mt-0.5"))}
              {head("return", "w-20", MEDIAN)}
              {head("year", "w-24", MEDIAN)}
            </TableRow>
          </TableHeader>
          <TableBody ref={table}>
            {rows.map((c) => (
              <TableRow key={c.key} data-key={c.key} className="h-16">
                <th scope="row" className="p-2 text-left font-medium"><Name club={c} /><span className="block text-[0.6875rem] font-normal text-muted-foreground tabular-nums">{num(c.reports)}건</span></th>
                <TableCell className="pe-4"><Spectrum results={c.results} /></TableCell>
                <TableCell className="h-16 py-0">{rate(c.hit, hits, c.usual)}</TableCell>
                <TableCell className="text-right">{against(c)}</TableCell>
                <TableCell className="h-16 py-0">{rate(c.beat, beats)}</TableCell>
                <TableCell className="text-right"><Signed value={c.change?.mid} /></TableCell>
                <TableCell className="text-right"><Signed value={c.year} /></TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>

      <div className="flex flex-col gap-3 md:hidden">
        <SegmentedControl value={by} onValueChange={(value) => pick(String(value))} aria-label="정렬" className="max-w-full">
          {["lead", "index", "double", "return"].map((key) => <SegmentedControlItem key={key} value={key}>{SORTS[key]!.label}</SegmentedControlItem>)}
        </SegmentedControl>
        <ul ref={cards} className="flex flex-col divide-y rounded-xl border" aria-label="학회별 매수 리포트 성적">
          {rows.map((c) => (
            <li key={c.key} data-key={c.key} className="flex flex-col gap-2 bg-background p-3 text-xs first:rounded-t-xl last:rounded-b-xl">
              <p className="flex items-baseline justify-between gap-2"><span className="text-sm font-semibold"><Name club={c} /> <span className="text-xs font-normal text-muted-foreground tabular-nums">{num(c.reports)}건</span></span><span><span className="sr-only">목표가 도달률, 같은 해 대비 </span>{against(c)}</span></p>
              <Spectrum results={c.results} />
              <dl className="grid grid-cols-[4.75rem_minmax(0,1fr)] items-center gap-x-2">
                <dt className="text-muted-foreground">목표가 도달률</dt><dd className="h-6">{rate(c.hit, hits, c.usual)}</dd>
                <dt className="text-muted-foreground">지수 상회</dt><dd className="h-6">{rate(c.beat, beats)}</dd>
                <dt className="text-muted-foreground">수익률 중앙값</dt><dd className="flex h-6 items-center justify-end gap-3"><span className="text-muted-foreground">현재</span><Signed value={c.change?.mid} /><span className="text-muted-foreground">1년</span><Signed value={c.year} /></dd>
              </dl>
            </li>
          ))}
        </ul>
      </div>
    </>
  )
}

const Name = ({ club }: { club: ClubRow }) => <Link href={`/clubs/${club.key}`} className="tap-area underline-offset-4 hover:underline">{club.label}</Link>
