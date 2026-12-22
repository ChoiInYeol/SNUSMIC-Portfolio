"use client"

import { IconArrowDown, IconArrowUp, IconArrowsSort, IconFileText, IconSearch } from "@tabler/icons-react"
import { Button } from "@workspace/ui/components/button"
import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from "@workspace/ui/components/empty"
import { Input } from "@workspace/ui/components/input"
import { Label } from "@workspace/ui/components/label"
import { SegmentedControl, SegmentedControlItem } from "@workspace/ui/components/segmented-control"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@workspace/ui/components/select"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import { cn } from "@workspace/ui/lib/utils"
import { useDeferredValue, useEffect, useMemo, useState } from "react"

import { Signed } from "@/components/signed"
import { date, pct, price, textUrl } from "@/lib/format"
import { compareReports, DEFAULT_SORT, loadReports, REPORT_PAGE as PAGE, type Sort, type SortKey } from "@/lib/report-rows"
import type { Report } from "@/lib/schemas"

type Era = "modern" | "archive" | "all"
const STANCE: Record<Report["stance"], string> = { buy: "매수", soft_buy: "중립", sell: "매도" }
const ISSUE: Record<string, string> = {
  no_price_on_or_after_report_date: "시세 없음",
  delisted: "상장폐지",
  missing_report_date: "발간일 없음",
  missing_market_prices: "시세 없음",
}

function SortHead({ label, column, sort, onSort, className }: {
  label: string; column: SortKey; sort: Sort; onSort: (key: SortKey) => void; className?: string
}) {
  const active = sort.key === column
  const Icon = !active ? IconArrowsSort : sort.desc ? IconArrowDown : IconArrowUp
  return (
    <TableHead scope="col" aria-sort={active ? (sort.desc ? "descending" : "ascending") : "none"} className={className}>
      <button
        type="button"
        onClick={() => onSort(column)}
        className="tap-area inline-flex items-center gap-1 rounded-sm font-medium outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
      >
        {label}
        <Icon aria-hidden className={cn("size-3.5", !active && "opacity-40")} />
      </button>
    </TableHead>
  )
}

function Target({ r }: { r: Report }) {
  if (r.target == null) return <span className="text-muted-foreground">–</span>
  return (
    <span className="flex flex-col items-end">
      <span>{price(r.target, r.market)}</span>
      <span className="text-[0.7rem] text-muted-foreground">{pct(r.upside_pct)}</span>
    </span>
  )
}

function Hit({ r }: { r: Report }) {
  if (r.target_hit == null) return <span className="text-muted-foreground">–</span>
  return r.target_hit
    ? <span className="font-medium">도달{r.days_to_target != null && <span className="font-normal text-muted-foreground"> · {r.days_to_target}일</span>}</span>
    : <span className="text-muted-foreground">미도달</span>
}

function Sources({ r }: { r: Report }) {
  return (
    <span className="inline-flex gap-2">
      {r.pdf_url && <a href={r.pdf_url} className="tap-area underline-offset-4 hover:underline" target="_blank" rel="noreferrer">원문</a>}
      <a href={textUrl(r.text_path)} className="tap-area inline-flex items-center gap-0.5 underline-offset-4 hover:underline" target="_blank" rel="noreferrer">
        <IconFileText aria-hidden className="size-3.5" />전사본
      </a>
    </span>
  )
}

/**
 * `initial` is the first page of the default view, rendered on the server; `total` is that view's size.
 * Every row arrives from loadReports() after mount; the controls wait for it so counts are never partial.
 */
export function ReportTable({ initial, total, clubs, caption, onlyClub }: {
  initial: Report[]
  total: number
  clubs: { key: string; label: string }[]
  caption: string
  onlyClub?: string
}) {
  const [all, setAll] = useState<Report[] | null>(null)
  const [failed, setFailed] = useState(false)
  const [query, setQuery] = useState("")
  const [club, setClub] = useState(onlyClub ?? "all")
  const [era, setEra] = useState<Era>("modern")
  const [sort, setSort] = useState<Sort>(DEFAULT_SORT)
  const [page, setPage] = useState(0)
  const deferredQuery = useDeferredValue(query)
  const labels = useMemo(() => new Map(clubs.map((c) => [c.key, c.label])), [clubs])
  const showClubFilter = !onlyClub
  const ready = all !== null

  useEffect(() => {
    let live = true
    loadReports().then((rows) => live && setAll(rows), () => live && setFailed(true))
    return () => { live = false }
  }, [])

  const rows = useMemo(() => {
    if (!all) return initial
    const q = deferredQuery.trim().toLowerCase()
    return all
      .filter((r) => (era === "all" || (era === "modern") === r.modern) && (club === "all" || r.club === club) &&
        (!q || r.name.toLowerCase().includes(q) || r.ticker.toLowerCase().includes(q)))
      .sort((a, b) => compareReports(a, b, sort))
  }, [all, initial, deferredQuery, era, club, sort])
  const count = ready ? rows.length : total

  const pages = Math.max(1, Math.ceil(count / PAGE))
  const current = Math.min(page, pages - 1)
  const visible = rows.slice(current * PAGE, (current + 1) * PAGE)
  const reset = <T,>(set: (v: T) => void) => (v: T) => { set(v); setPage(0) }
  const onSort = (key: SortKey) => {
    setSort((s) => (s.key === key ? { key, desc: !s.desc } : { key, desc: true }))
    setPage(0)
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-end gap-3">
        <div className="flex min-w-48 flex-1 flex-col gap-1.5">
          <Label htmlFor="report-search" className="text-xs text-muted-foreground">종목 검색</Label>
          <div className="relative">
            <IconSearch aria-hidden className="pointer-events-none absolute top-1/2 left-2 size-3.5 -translate-y-1/2 text-muted-foreground" />
            <Input id="report-search" type="search" value={query} disabled={!ready} onChange={(e) => reset(setQuery)(e.target.value)} placeholder="종목명 또는 코드" className="ps-7" />
          </div>
        </div>
        {showClubFilter && (
          <div className="flex flex-col gap-1.5">
            <span id="report-club-label" className="text-xs text-muted-foreground">학회</span>
            <Select value={club} disabled={!ready} onValueChange={(v) => reset(setClub)(v ?? "all")} items={[{ value: "all", label: "전체 학회" }, ...clubs.map((c) => ({ value: c.key, label: c.label }))]}>
              <SelectTrigger aria-labelledby="report-club-label" className="min-w-36">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="all">전체 학회</SelectItem>
                {clubs.map((c) => <SelectItem key={c.key} value={c.key}>{c.label}</SelectItem>)}
              </SelectContent>
            </Select>
          </div>
        )}
        <div className="flex flex-col gap-1.5">
          <span id="report-era-label" className="text-xs text-muted-foreground">기간</span>
          <SegmentedControl aria-labelledby="report-era-label" value={era} disabled={!ready} onValueChange={(v) => v && reset(setEra)(v as Era)}>
            <SegmentedControlItem value="modern">2019.07 이후</SegmentedControlItem>
            <SegmentedControlItem value="archive">이전</SegmentedControlItem>
            <SegmentedControlItem value="all">전체</SegmentedControlItem>
          </SegmentedControl>
        </div>
      </div>

      <p className="text-xs text-muted-foreground" aria-live="polite">
        {count.toLocaleString("ko-KR")}건
        {!ready && (failed ? " · 전체 목록을 불러오지 못해 최근 리포트만 보여 줍니다. 새로고침해 주세요." : " · 전체 목록을 불러오는 중")}
      </p>

      {count === 0 ? (
        <Empty className="border">
          <EmptyHeader>
            <EmptyTitle>조건에 맞는 리포트가 없습니다</EmptyTitle>
            <EmptyDescription>검색어를 지우거나 기간을 전체로 바꿔 보세요.</EmptyDescription>
          </EmptyHeader>
        </Empty>
      ) : (
        <>
          <div className="hidden rounded-xl border md:block">
            <Table>
              <TableCaption className="sr-only">{caption}</TableCaption>
              <TableHeader>
                <TableRow>
                  <SortHead label="발간일" column="date" sort={sort} onSort={onSort} />
                  <TableHead scope="col">종목</TableHead>
                  {showClubFilter && <TableHead scope="col">학회</TableHead>}
                  <TableHead scope="col">의견</TableHead>
                  <SortHead label="목표가 · 상승여력" column="upside_pct" sort={sort} onSort={onSort} className="text-right" />
                  <SortHead label="현재 수익률" column="return_pct" sort={sort} onSort={onSort} className="text-right" />
                  <SortHead label="초과수익" column="alpha_pct" sort={sort} onSort={onSort} className="text-right" />
                  <SortHead label="24개월 최고" column="peak_pct" sort={sort} onSort={onSort} className="text-right" />
                  <TableHead scope="col">목표가</TableHead>
                  <TableHead scope="col">자료</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {visible.map((r) => (
                  <TableRow key={r.id}>
                    <TableCell className="whitespace-nowrap tabular-nums">{date(r.date)}</TableCell>
                    <th scope="row" className="p-2 text-left font-medium">
                      {r.name} <span className="text-[0.7rem] font-normal text-muted-foreground">{r.ticker}</span>
                    </th>
                    {showClubFilter && <TableCell className="whitespace-nowrap">{labels.get(r.club) ?? r.club}</TableCell>}
                    <TableCell>{STANCE[r.stance]}</TableCell>
                    <TableCell className="text-right tabular-nums"><Target r={r} /></TableCell>
                    <TableCell className="text-right">{r.issue ? <span className="text-muted-foreground">{ISSUE[r.issue] ?? r.issue}</span> : <Signed value={r.return_pct} />}</TableCell>
                    <TableCell className="text-right"><Signed value={r.alpha_pct} /></TableCell>
                    <TableCell className="text-right"><Signed value={r.peak_pct} /></TableCell>
                    <TableCell className="whitespace-nowrap"><Hit r={r} /></TableCell>
                    <TableCell className="whitespace-nowrap"><Sources r={r} /></TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>

          <ul className="flex flex-col divide-y rounded-xl border md:hidden" aria-label={caption}>
            {visible.map((r) => (
              <li key={r.id} className="flex flex-col gap-1.5 p-3 text-sm">
                <div className="flex items-baseline justify-between gap-2">
                  <span className="font-medium">{r.name} <span className="text-xs font-normal text-muted-foreground">{r.ticker}</span></span>
                  {r.issue ? <span className="text-xs text-muted-foreground">{ISSUE[r.issue] ?? r.issue}</span> : <Signed value={r.return_pct} className="font-medium" />}
                </div>
                <div className="flex flex-wrap gap-x-3 gap-y-1 text-xs text-muted-foreground">
                  <span className="tabular-nums">{date(r.date)}</span>
                  {showClubFilter && <span>{labels.get(r.club) ?? r.club}</span>}
                  <span>{STANCE[r.stance]}</span>
                  {r.target != null && <span className="tabular-nums">목표 {price(r.target, r.market)} ({pct(r.upside_pct)})</span>}
                  <span>최고 <Signed value={r.peak_pct} /></span>
                  <span><Hit r={r} /></span>
                </div>
                <div className="text-xs"><Sources r={r} /></div>
              </li>
            ))}
          </ul>

          <nav aria-label="리포트 페이지" className="flex items-center justify-between gap-2 text-xs">
            <Button variant="outline" size="sm" disabled={current === 0} onClick={() => setPage(current - 1)}>이전</Button>
            <span className="tabular-nums text-muted-foreground">{current + 1} / {pages} 페이지</span>
            <Button variant="outline" size="sm" disabled={!ready || current >= pages - 1} onClick={() => setPage(current + 1)}>다음</Button>
          </nav>
        </>
      )}
    </div>
  )
}
