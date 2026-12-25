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
const SORTS: Record<string, { label: string; detail?: string; value: (c: ClubRow) => number | null }> = {
  lead: { label: "같은 해 평균보다", value: lead }, hit: { label: "목표가 도달률", value: (c) => c.hit?.mid ?? null }, double: { label: "2배 이상 오른 비율", value: (c) => doubledShare(c.results) },
  index: { label: "지수를 이긴 비율", value: (c) => c.beat?.mid ?? null }, return: { label: "현재 수익률", detail: "가운데 값", value: (c) => c.change?.mid ?? null },
  year: { label: "1년 뒤 수익률", detail: "가운데 값", value: (c) => c.year }, count: { label: "학회", value: (c) => c.reports },
}
const KEYS = Object.keys(SORTS)
const SAY = { 1: "뚜렷이 높음", 0: "우연일 수 있음", [-1]: "뚜렷이 낮음" }
/** The orders offered on a phone, in fewer words. */
const SHORT = { lead: "목표가 도달", index: "지수를 이김", double: "2배 이상", return: "현재 수익률" }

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
    <SortHead label={SORTS[key]!.label} detail={SORTS[key]!.detail} desc={by === key ? !turned : null} onSort={() => press(key)} className={className}>{children}</SortHead>
  )
  const scale = (domain: Domain, className?: string) => <Scale domain={domain} ticks={domain} format={(v) => pct(v, 0, false)} className={className} />
  const rate = (span: Span | null, domain: Domain, tick?: number | null) => (
    <span className="flex h-full items-center gap-2">
      <Interval span={span} domain={domain} tick={tick} /><span className="w-9 shrink-0 text-right font-medium tabular-nums">{pct(span?.mid, 0, false)}</span>
      {span?.range && <span className="sr-only">실제로는 {pct(span.range[0], 0, false)}에서 {pct(span.range[1], 0, false)} 사이일 수 있음{tick != null && `, 같은 해 리포트 평균 ${pct(tick, 0, false)}`}</span>}
    </span>
  )
  const against = (c: ClubRow) => {
    const verdict = verdictOf(c)
    return <><Signed value={lead(c)} points className={cn("font-medium", !verdict && "text-foreground")} /><span className="block text-[0.6875rem] text-muted-foreground max-lg:ms-1.5 max-lg:inline">{SAY[verdict]}</span></>
  }

  return (
    <>
      <div className="hidden rounded-xl border lg:block">
        <Table className="table-fixed">
          <TableCaption className="sr-only">학회별 매수 리포트 성적</TableCaption>
          <TableHeader>
            <TableRow className="align-top [&>th]:h-auto [&>th]:py-2">
              {head("count", "w-30 text-left", <span className="mt-0.5 block h-3.5 text-[0.625rem] font-normal text-muted-foreground">리포트 수</span>)}
              {head("double", "text-left")}
              {head("hit", "text-left", scale(hits, "me-11 mt-0.5"))}
              {head("lead", "w-31")}
              {head("index", "w-[19%] text-left", scale(beats, "me-11 mt-0.5"))}
              {head("return", "w-24")}
              {head("year", "w-27")}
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

      <div className="flex flex-col gap-3 lg:hidden">
        <SegmentedControl value={by} onValueChange={(value) => pick(String(value))} aria-label="정렬 기준" className="max-w-full">
          {Object.entries(SHORT).map(([key, label]) => <SegmentedControlItem key={key} value={key}>{label}</SegmentedControlItem>)}
        </SegmentedControl>
        <ul ref={cards} className="flex flex-col divide-y rounded-xl border" aria-label="학회별 매수 리포트 성적">
          {rows.map((c) => (
            <li key={c.key} data-key={c.key} className="flex flex-col gap-2 bg-background p-3 text-xs first:rounded-t-xl last:rounded-b-xl">
              <p className="text-sm font-semibold"><Name club={c} /> <span className="text-xs font-normal text-muted-foreground tabular-nums">리포트 {num(c.reports)}건</span></p>
              <Spectrum results={c.results} />
              <dl className="grid grid-cols-[5.75rem_minmax(0,1fr)] items-center gap-x-2">
                <dt className="text-muted-foreground">목표가 도달률</dt><dd className="h-6">{rate(c.hit, hits, c.usual)}</dd>
                <dt className="text-muted-foreground">같은 해 평균보다</dt><dd className="flex h-6 items-center justify-end">{against(c)}</dd>
                <dt className="text-muted-foreground">지수를 이긴 비율</dt><dd className="h-6">{rate(c.beat, beats)}</dd>
                <div className="col-span-2 flex h-6 items-center justify-between"><dt className="text-muted-foreground">현재 수익률 (가운데 값)</dt><dd><Signed value={c.change?.mid} /></dd></div>
                <div className="col-span-2 flex h-6 items-center justify-between"><dt className="text-muted-foreground">1년 뒤 수익률 (가운데 값)</dt><dd><Signed value={c.year} /></dd></div>
              </dl>
            </li>
          ))}
        </ul>
      </div>
    </>
  )
}

const Name = ({ club }: { club: ClubRow }) => <Link href={`/clubs/${club.key}`} className="tap-area underline-offset-4 hover:underline">{club.label}</Link>
