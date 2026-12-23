"use client"

import { IconSearch } from "@tabler/icons-react"
import { Button } from "@workspace/ui/components/button"
import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from "@workspace/ui/components/empty"
import { Input } from "@workspace/ui/components/input"
import { SegmentedControl, SegmentedControlItem } from "@workspace/ui/components/segmented-control"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@workspace/ui/components/select"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import { cn } from "@workspace/ui/lib/utils"
import { useDeferredValue, useEffect, useMemo, useRef, useState } from "react"

import { Skyline } from "@/components/account/skyline"
import { KpiList } from "@/components/kpi"
import { Signed } from "@/components/signed"
import { SortHead } from "@/components/sort-head"
import { StockName } from "@/components/stock/stock-name"
import { date, num, pct, price } from "@/lib/format"
import { useNear } from "@/lib/near"
import { useQueryState } from "@/lib/query"
import { byReturn, loadTrades, matches, RESULTS, summarize, type Summary, type Trade } from "@/lib/trades"

const PAGE = 10
const ORDERS = { sold: (a: Trade, b: Trade) => b.sold.localeCompare(a.sold), return: (a: Trade, b: Trade) => b.return_pct - a.return_pct, days: (a: Trade, b: Trade) => b.days - a.days }
type Order = keyof typeof ORDERS
const day = (value: string) => date(value).slice(2)

/** What the model book bought and sold again. `first` and `summary` are in the page; the whole list loads when it comes into view. */
export function ClosedTrades({ first, summary, years, clubs }: { first: Trade[]; summary: Summary; years: string[]; clubs: { key: string; label: string }[] }) {
  const [all, setAll] = useState<Trade[] | null>(null), [failed, setFailed] = useState(false)
  const [result, setResult] = useQueryState("result", "all"), [year, setYear] = useQueryState("year", "all"), [club, setClub] = useQueryState("club", "all")
  const [order, setOrder] = useQueryState("order", "sold"), [typed, setTyped] = useState(""), word = useDeferredValue(typed)
  const key = (order.replace("-", "") in ORDERS ? order.replace("-", "") : "sold") as Order, reversed = order.endsWith("-")
  // A page number belongs to one view: another filter or order starts again at the first.
  const view = [result, year, club, word, order].join("|"), [paged, setPaged] = useState({ view, page: 0 })
  const box = useRef<HTMLDivElement>(null), near = useNear(box)

  useEffect(() => {
    if (!near || failed) return
    let live = true
    loadTrades().then((trades) => live && setAll(trades), () => live && setFailed(true))
    return () => { live = false }
  }, [near, failed])

  const found = useMemo(() => all?.filter((t) => matches(t, { result, year, club, word })) ?? null, [all, result, year, club, word])
  const ranked = useMemo(() => found && byReturn(found), [found])
  const sorted = useMemo(() => found && [...found].sort((a, b) => ORDERS[key](a, b) * (reversed ? -1 : 1)), [found, key, reversed])
  const stats = found ? summarize(found) : summary
  const pages = sorted ? Math.max(1, Math.ceil(sorted.length / PAGE)) : Math.ceil(summary.n / PAGE), page = paged.view === view ? Math.min(paged.page, pages - 1) : 0
  const rows = sorted?.slice(page * PAGE, (page + 1) * PAGE) ?? first
  const nameOf = (key: string) => clubs.find((c) => c.key === key)?.label ?? "–"
  const place = `${num(stats?.n ?? 0)}건, ${page + 1} / ${pages} 페이지`
  /** The button that clears goes away with the empty list, so the keyboard's place moves to the list as a whole. */
  const clear = () => { setResult(null); setYear(null); setClub(null); setTyped(""); setPaged({ view: "", page: 0 }); box.current?.focus({ preventScroll: true }) }
  const head = (column: Order, label: string) => (
    <SortHead label={label} onSort={() => setOrder(column === key && !reversed ? `${column}-` : column)} sorted={column !== key ? null : reversed ? "ascending" : "descending"} />
  )
  const choice = (label: string, value: string, set: (next: string | null) => void, every: string, options: { value: string; label: string }[]) => (
    <Select value={value} disabled={!all} onValueChange={(next) => set(next ? String(next) : null)} items={[{ value: "all", label: every }, ...options]}>
      <SelectTrigger aria-label={label} className="min-w-28"><SelectValue /></SelectTrigger>
      <SelectContent><SelectItem value="all">{every}</SelectItem>{options.map((o) => <SelectItem key={o.value} value={o.value}>{o.label}</SelectItem>)}</SelectContent>
    </Select>
  )

  return (
    <div ref={box} tabIndex={-1} role="group" aria-label="끝낸 매매" className="flex flex-col gap-4 outline-none">
      <p className="sr-only" aria-live="polite">{all && (stats ? place : "조건에 맞는 매매가 없습니다")}</p>
      <div className="flex flex-wrap items-center gap-2">
        <SegmentedControl value={result in RESULTS ? result : "all"} disabled={!all} onValueChange={(value) => value && setResult(value)} aria-label="결과">
          {Object.entries(RESULTS).map(([value, label]) => <SegmentedControlItem key={value} value={value}>{label}</SegmentedControlItem>)}
        </SegmentedControl>
        {choice("매도 연도", year, setYear, "모든 연도", years.map((y) => ({ value: y, label: `${y}년` })))}
        {choice("학회", club, setClub, "모든 학회", clubs.map((c) => ({ value: c.key, label: c.label })))}
        <div className="relative min-w-36 flex-1 sm:ms-auto sm:max-w-52">
          <IconSearch aria-hidden className="pointer-events-none absolute start-2 top-1/2 size-3.5 -translate-y-1/2 text-muted-foreground" />
          <Input type="search" aria-label="종목 검색" placeholder="종목명, 코드" value={typed} disabled={!all} onChange={(event) => setTyped(event.target.value)} className="ps-7" />
        </div>
      </div>
      {failed && (
        <p role="alert" className="flex flex-wrap items-center gap-3 text-sm">전체 매매를 불러오지 못해 최근 {first.length}건만 보여 줍니다. <Button variant="outline" size="sm" onClick={() => setFailed(false)}>다시 시도</Button></p>
      )}

      {!stats ? (
        <Empty className="border">
          <EmptyHeader><EmptyTitle>조건에 맞는 매매가 없습니다</EmptyTitle><EmptyDescription><Button variant="outline" size="sm" onClick={clear}>조건 지우기</Button></EmptyDescription></EmptyHeader>
        </Empty>
      ) : (
        <>
          <KpiList items={[
            { label: "승률", value: pct((stats.wins / stats.n) * 100, 1, false), detail: `이익 ${num(stats.wins)}건, 손실 ${num(stats.n - stats.wins)}건` },
            { label: "평균 수익률", value: <Signed value={stats.average} />, detail: <span className="break-keep">이익 <Signed value={stats.win} />, 손실 <Signed value={stats.loss} /></span> },
            { label: `이익 중 상위 ${stats.best}건의 몫`, value: pct(stats.bestShare, 0, false), detail: `최고 ${pct(stats.returns[0], 0)}, 최저 ${pct(stats.returns.at(-1), 0)}` },
            { label: "평균 보유", value: `${num(stats.days)}일`, detail: `매매 ${num(stats.n)}건` },
          ]} />
          <Skyline key={view} returns={stats.returns} best={Math.min(stats.best, stats.wins)} read={(i) => { const t = ranked?.[i]; return t ? `${t.name} ${pct(t.return_pct)}, ${num(t.days)}일 보유, ${day(t.sold)} 매도` : null }} />

          <div className="hidden rounded-xl border md:block">
            <Table>
              <TableCaption className="sr-only">매수했다가 매도한 종목</TableCaption>
              <TableHeader>
                <TableRow>
                  <TableHead scope="col">종목</TableHead>
                  <TableHead scope="col">학회</TableHead>
                  <TableHead scope="col" className="text-right">매수일</TableHead>
                  {head("sold", "매도일")}
                  {head("days", "보유")}
                  <TableHead scope="col" className="text-right">매수가</TableHead>
                  <TableHead scope="col" className="text-right">매도가</TableHead>
                  {head("return", "수익률")}
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((t) => (
                  <TableRow key={`${t.ticker}-${t.bought}`}>
                    <th scope="row" className="max-w-56 truncate p-2 text-left font-medium"><StockName name={t.name} ticker={t.ticker} /></th>
                    <TableCell className="whitespace-nowrap text-muted-foreground">{nameOf(t.club)}</TableCell>
                    <TableCell className="text-right whitespace-nowrap">{day(t.bought)}</TableCell>
                    <TableCell className="text-right whitespace-nowrap">{day(t.sold)}</TableCell>
                    <TableCell className="text-right">{num(t.days)}일</TableCell>
                    <TableCell className="text-right whitespace-nowrap">{price(t.entry, t.market)}</TableCell>
                    <TableCell className="text-right whitespace-nowrap">{price(t.exit, t.market)}</TableCell>
                    <TableCell className="text-right font-semibold"><Signed value={t.return_pct} /></TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
          <ul className="flex flex-col divide-y rounded-xl border bg-card md:hidden" aria-label="매수했다가 매도한 종목">
            {rows.map((t) => (
              <li key={`${t.ticker}-${t.bought}`} className="flex items-center justify-between gap-3 px-4 py-2.5 text-sm">
                <span className="flex min-w-0 flex-col">
                  <span className="truncate font-medium"><StockName name={t.name} ticker={t.ticker} /></span>
                  <span className="truncate text-xs text-muted-foreground tabular-nums">{day(t.bought)} – {day(t.sold)}, {nameOf(t.club)}</span>
                </span>
                <span className="flex shrink-0 flex-col items-end"><Signed value={t.return_pct} className="font-semibold" /><span className="text-xs text-muted-foreground tabular-nums">{num(t.days)}일</span></span>
              </li>
            ))}
          </ul>
          <nav aria-label="매매 내역 페이지" className="flex items-center justify-between gap-3 text-xs text-muted-foreground tabular-nums">
            <span className={cn(!all && "invisible")}>{place}</span>
            <span className="flex gap-2">
              <Button variant="outline" size="sm" disabled={!all || page === 0} onClick={() => setPaged({ view, page: page - 1 })}>이전</Button>
              <Button variant="outline" size="sm" disabled={!all || page >= pages - 1} onClick={() => setPaged({ view, page: page + 1 })}>다음</Button>
            </span>
          </nav>
        </>
      )}
    </div>
  )
}
