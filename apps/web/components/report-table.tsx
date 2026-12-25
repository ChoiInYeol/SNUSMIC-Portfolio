"use client"

import { IconSearch } from "@tabler/icons-react"
import { Button } from "@workspace/ui/components/button"
import { Empty, EmptyContent, EmptyDescription, EmptyHeader, EmptyTitle } from "@workspace/ui/components/empty"
import { Input } from "@workspace/ui/components/input"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import { cn } from "@workspace/ui/lib/utils"
import { startTransition, useCallback, useEffect, useMemo, useState } from "react"

import { IndustryLink } from "@/components/market/industry-link"
import { Hit, ISSUE, Sources, STANCE, Target } from "@/components/report-cells"
import { FilterChips, FilterSelect, HIT, industryOptions, MARKETS, periodOptions, resultOptions, STANCES, useFilters } from "@/components/reports/filters"
import { SortHead } from "@/components/sort-head"
import { Swatch } from "@/components/reports/swatch"
import { Signed } from "@/components/signed"
import { StockName } from "@/components/stock/stock-name"
import { date, num, pct } from "@/lib/format"
import { setQuery, useQueryText } from "@/lib/query"
import { FILTER_KEYS, matcher } from "@/lib/report-filter"
import { industryLookup, type Industries } from "@/lib/report-industries"
import { loadReports, REPORT_PAGE as PAGE } from "@/lib/report-rows"
import { compareReports, nextSort, readSort, SORTS, writeSort, type Sort, type SortKey } from "@/lib/report-sort"
import type { Report } from "@/lib/schemas"
import { resultOf } from "@/lib/wall"

/**
 * Every report, under the same filters as the wall. `initial` is the first page of the default view, rendered on the
 * server, and `total` that view's size; the other rows arrive once, after the page is shown.
 */
export function ReportTable({ initial, total, clubs, industries, caption, onlyClub }: {
  initial: Report[]
  total: number
  clubs: { key: string; label: string }[]
  industries: Industries
  caption: string
  onlyClub?: string
}) {
  const [all, setAll] = useState<Report[] | null>(null)
  const [failed, setFailed] = useState(false)
  const text = useQueryText(), query = useMemo(() => new URLSearchParams(text), [text])
  const [every, setFilters] = useFilters()
  const filters = useMemo(() => (onlyClub ? { ...every, club: onlyClub } : every), [every, onlyClub])
  const industryOf = useMemo(() => industryLookup(industries), [industries])
  const labels = useMemo(() => new Map(clubs.map((c) => [c.key, c.label])), [clubs])
  const clubOf = (key: string) => labels.get(key) ?? key
  const shownFilters = onlyClub ? FILTER_KEYS.filter((key) => key !== "club") : FILTER_KEYS
  const sortText = query.get("sort"), sort = readSort(sortText)

  useEffect(() => {
    let live = true
    loadReports().then((rows) => { if (live) startTransition(() => setAll(rows)) }, () => live && setFailed(true))
    return () => { live = false }
  }, [])

  const { rows, whole } = useMemo(() => {
    if (!all) return { rows: initial, whole: total }
    const period = all.filter(matcher({ club: onlyClub, period: filters.period }, industryOf))
    return { rows: period.filter(matcher(filters, industryOf)).sort((a, b) => compareReports(a, b, readSort(sortText))), whole: period.length }
  }, [all, initial, total, filters, industryOf, onlyClub, sortText])

  const ready = all !== null, count = ready ? rows.length : total
  const pages = Math.max(1, Math.ceil(count / PAGE)), page = Math.min(Math.max(1, Number(query.get("page")) || 1), pages)
  const visible = rows.slice((page - 1) * PAGE, page * PAGE)
  const onSort = (next: Sort) => setQuery({ sort: writeSort(next) === "date" ? null : writeSort(next), page: null })
  const onSearch = useCallback((text: string) => setFilters({ q: text || null }), [setFilters])
  const turn = (to: number) => setQuery({ page: to > 1 ? String(to) : null })
  const industryChoices = useMemo(() => industryOptions(industries), [industries])
  const head = (label: string, column: SortKey, className?: string, detail?: string) => <SortHead label={label} detail={detail} desc={sort.key === column ? sort.desc : null} onSort={() => onSort(nextSort(sort, column))} className={className} />

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-col gap-2 md:flex-row md:flex-wrap md:items-center">
        <Search value={query.get("q") ?? ""} disabled={!ready} onSearch={onSearch} />
        <div className="-mx-4 flex gap-1.5 overflow-x-auto px-4 [scrollbar-width:none] md:mx-0 md:flex-wrap md:overflow-visible md:px-0">
          <div className="shrink-0 md:hidden">
            <FilterSelect
              label="최신순" rest="최신순" value={writeSort(sort) === "date" ? undefined : writeSort(sort)} disabled={!ready}
              options={SORTS.flatMap((s) => [true, false].map((desc) => ({ value: writeSort({ key: s.key, desc }), label: desc ? s.down : s.up }))).filter((o) => o.value !== "date")}
              onChange={(value) => setQuery({ sort: value, page: null })}
            />
          </div>
          <FilterSelect label="기간" rest="2019년 7월 이후" value={filters.period} disabled={!ready} options={periodOptions(all)} onChange={(value) => setFilters({ period: value })} />
          {!onlyClub && <FilterSelect label="학회" value={filters.club} disabled={!ready} options={clubs.map((c) => ({ value: c.key, label: c.label }))} onChange={(value) => setFilters({ club: value })} />}
          <FilterSelect label="업종" value={filters.industry} disabled={!ready} options={industryChoices} onChange={(value) => setFilters({ industry: value })} />
          <FilterSelect label="현재 수익률" value={filters.now} disabled={!ready} options={resultOptions(filters.now)} onChange={(value) => setFilters({ now: value })} />
          <FilterSelect label="목표가" value={filters.hit} disabled={!ready} options={HIT} onChange={(value) => setFilters({ hit: value })} />
          <FilterSelect label="의견" value={filters.stance} disabled={!ready} options={STANCES} onChange={(value) => setFilters({ stance: value })} />
          {!onlyClub && <FilterSelect label="시장" value={filters.market} disabled={!ready} options={MARKETS} onChange={(value) => setFilters({ market: value })} />}
        </div>
      </div>

      <div className="flex min-h-7 flex-wrap items-center gap-x-3 gap-y-1.5">
        <p role="status" className="text-sm tabular-nums">
          {!filters.period && <span className="text-muted-foreground">2019년 7월 이후 </span>}<span className="font-semibold">{num(count)}건</span>
          {count !== whole && <span className="text-muted-foreground"> / 전체 {num(whole)}건</span>}
          {failed && <span className="text-xs text-muted-foreground"> 목록을 다 불러오지 못해 최근 리포트만 보입니다. 새로고침해 주세요.</span>}
        </p>
        <FilterChips filters={filters} only={shownFilters} clubOf={clubOf} onChange={setFilters} />
      </div>

      {count === 0 ? (
        <Empty className="border">
          <EmptyHeader>
            <EmptyTitle>조건에 맞는 리포트가 없습니다</EmptyTitle>
            <EmptyDescription>필터를 하나씩 풀어 보세요.</EmptyDescription>
          </EmptyHeader>
          <EmptyContent><Button variant="outline" size="sm" onClick={() => setFilters(Object.fromEntries(shownFilters.map((key) => [key, null])))}>모두 해제</Button></EmptyContent>
        </Empty>
      ) : (
        <>
          <div className="hidden rounded-xl border md:block">
            <Table>
              <TableCaption className="sr-only">{caption}</TableCaption>
              <TableHeader>
                <TableRow>
                  {head("발간일", "date", "text-left")}
                  <TableHead scope="col">종목</TableHead>
                  {!onlyClub && <TableHead scope="col">학회</TableHead>}
                  {head("목표가", "upside_pct", undefined, "목표 수익률")}
                  {head("현재 수익률", "return_pct")}
                  {head("최고 수익률", "peak_pct", undefined, "발간 후 2년 안")}
                  {head("목표가 도달", "days_to_target", "text-left")}
                  <TableHead scope="col">자료</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {visible.map((r) => (
                  <TableRow key={r.id}>
                    <TableCell className="whitespace-nowrap">{date(r.date)}</TableCell>
                    <th scope="row" className="p-2 text-left font-medium">
                      <StockName name={r.name} ticker={r.ticker} /><Stance r={r} />
                      <span className="block text-[0.7rem] font-normal text-muted-foreground"><Industry r={r} name={industryOf(r)} /></span>
                    </th>
                    {!onlyClub && <TableCell>{clubOf(r.club)}</TableCell>}
                    <TableCell className="text-right"><Target r={r} /></TableCell>
                    <TableCell className="text-right"><Now r={r} /></TableCell>
                    <TableCell className="text-right"><Signed value={r.peak_pct} /></TableCell>
                    <TableCell className="whitespace-nowrap"><Hit r={r} /></TableCell>
                    <TableCell className="whitespace-normal"><Sources r={r} /></TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>

          <ul className="flex flex-col divide-y rounded-xl border md:hidden" aria-label={caption}>
            {visible.map((r) => (
              <li key={r.id} className="flex flex-col gap-1 p-3 text-sm">
                <div className="flex items-baseline justify-between gap-2">
                  <span className="min-w-0 truncate font-medium"><StockName name={r.name} ticker={r.ticker} /><Stance r={r} /></span>
                  <Now r={r} className="font-semibold" />
                </div>
                <div className="flex flex-wrap gap-x-2.5 text-xs text-muted-foreground tabular-nums">
                  <span>{date(r.date)}</span>{!onlyClub && <span>{clubOf(r.club)}</span>}<Industry r={r} name={industryOf(r)} />
                </div>
                <div className="flex flex-wrap items-baseline gap-x-2.5 text-xs text-muted-foreground tabular-nums">
                  <span>2년 안 최고 {pct(r.peak_pct, 0)}</span>
                  {r.upside_pct != null && <span>목표 수익률 {pct(r.upside_pct, 0)} <Hit r={r} /></span>}
                  <span className="ms-auto"><Sources r={r} /></span>
                </div>
              </li>
            ))}
          </ul>

          <nav aria-label="리포트 페이지" className="flex items-center justify-between gap-2 text-xs">
            <Button variant="outline" size="sm" disabled={!ready || page === 1} onClick={() => turn(page - 1)}>이전</Button>
            <span className="text-muted-foreground tabular-nums">{num(count)}건 중 {num((page - 1) * PAGE + 1)}~{num(Math.min(page * PAGE, count))}</span>
            <Button variant="outline" size="sm" disabled={!ready || page === pages} onClick={() => turn(page + 1)}>다음</Button>
          </nav>
        </>
      )}
    </div>
  )
}

/** Shows what is typed at once and hands it on when the typing rests. */
function Search({ value, disabled, onSearch }: { value: string; disabled: boolean; onSearch: (text: string) => void }) {
  const [typed, setTyped] = useState<string | null>(null)
  useEffect(() => {
    if (typed === null) return
    const timer = setTimeout(() => { onSearch(typed); setTyped(null) }, 180)
    return () => clearTimeout(timer)
  }, [typed, onSearch])
  return (
    <div className="relative min-w-52 md:flex-1">
      <IconSearch aria-hidden className="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-muted-foreground" />
      <Input type="search" aria-label="종목명 또는 종목코드" placeholder="종목명 또는 종목코드" value={typed ?? value} disabled={disabled} onChange={(e) => setTyped(e.target.value)} className="h-8 ps-8 md:h-7" />
    </div>
  )
}

function Now({ r, className }: { r: Report; className?: string }) {
  if (r.issue) return <span className="text-xs text-muted-foreground">{ISSUE[r.issue] ?? r.issue}</span>
  return <span className={cn("inline-flex items-center gap-1.5 whitespace-nowrap", className)}><Swatch look={resultOf(r, "now")} /><Signed value={r.return_pct} className="min-w-15 text-right" /></span>
}

/** Nearly every report says buy: only the others say so. */
const Stance = ({ r }: { r: Report }) => (r.stance === "buy" ? null : <span className="ms-1.5 rounded-sm bg-muted px-1 py-0.5 text-[0.625rem] font-medium text-muted-foreground">{STANCE[r.stance]}</span>)

const Industry = ({ r, name }: { r: Report; name: string | null }) => <IndustryLink market={r.market === "US" ? "US" : "KR"} name={name} />
