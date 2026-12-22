"use client"

import { IconArrowDown, IconArrowUp, IconArrowsSort, IconSearch } from "@tabler/icons-react"
import { Button } from "@workspace/ui/components/button"
import { Empty, EmptyDescription, EmptyHeader, EmptyTitle } from "@workspace/ui/components/empty"
import { Input } from "@workspace/ui/components/input"
import { Label } from "@workspace/ui/components/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@workspace/ui/components/select"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import { cn } from "@workspace/ui/lib/utils"
import { useDeferredValue, useEffect, useMemo, useState } from "react"

import { RsPath } from "@/components/market/rs-track"
import { Held } from "@/components/market/stage"
import { Signed } from "@/components/signed"
import { StockName } from "@/components/stock/stock-name"
import { num } from "@/lib/format"
import type { Market, Stock } from "@/lib/schemas"
import { compareStocks, loadStocks, STOCK_PAGE as PAGE, type StockKey } from "@/lib/stock-rows"

const COLUMNS: { key: StockKey; label: string }[] = [
  { key: "change", label: "한 달 변화" }, { key: "return_1m", label: "1개월" }, { key: "return_3m", label: "3개월" },
  { key: "return_12m", label: "12개월" }, { key: "from_high", label: "1년 고점 대비" },
]

function Change({ s }: { s: Stock }) {
  if (s.rs_month_ago == null) return <span className="text-muted-foreground">–</span>
  const d = s.rs - s.rs_month_ago
  return <span className={cn("tabular-nums", d > 0 ? "text-up" : d < 0 ? "text-down" : "text-muted-foreground")}>{d > 0 ? "+" : d < 0 ? "-" : ""}{Math.abs(d)}</span>
}

/** Every ranked share of one market. `initial` is the server-rendered first page; the rest loads after mount. */
export function StockRanking({ market, industries, industry, onIndustry, initial, total, held, linked }: {
  market: Market
  industries: string[]
  industry: string | null
  onIndustry: (name: string | null) => void
  initial: Stock[]
  total: number
  held: Set<string>
  linked: Set<string>
}) {
  const [all, setAll] = useState<Stock[] | null>(null)
  const [failed, setFailed] = useState(false)
  const [query, setQuery] = useState("")
  const [sort, setSort] = useState<{ key: StockKey; desc: boolean }>({ key: "rs", desc: true })
  // A page number belongs to one view: another market, industry, search or order starts again at the first.
  const view = `${market}|${industry}|${query}|${sort.key}|${sort.desc}`
  const [paged, setPaged] = useState({ view, page: 0 })
  const word = useDeferredValue(query).trim().toLowerCase()
  const ready = all !== null

  useEffect(() => {
    let live = true
    loadStocks().then((rows) => live && setAll(rows), () => live && setFailed(true))
    return () => { live = false }
  }, [])

  const rows = useMemo(() => (all ?? initial)
    .filter((s) => s.market === market && (!industry || s.industry === industry)
      && (!word || s.name.toLowerCase().includes(word) || s.ticker.toLowerCase().includes(word)))
    .sort((a, b) => compareStocks(a, b, sort.key, sort.desc)), [all, initial, market, industry, word, sort])
  const count = ready || industry ? rows.length : total
  const pages = Math.max(1, Math.ceil(count / PAGE))
  const current = Math.min(paged.view === view ? paged.page : 0, pages - 1)
  const visible = rows.slice(current * PAGE, (current + 1) * PAGE)
  const head = (key: StockKey, label: string) => {
    const active = sort.key === key
    const Icon = !active ? IconArrowsSort : sort.desc ? IconArrowDown : IconArrowUp
    return (
      <TableHead key={key} scope="col" aria-sort={active ? (sort.desc ? "descending" : "ascending") : "none"} className="text-right">
        <button type="button" disabled={!ready} onClick={() => setSort({ key, desc: active ? !sort.desc : true })}
          className="tap-area inline-flex items-center gap-1 rounded-sm font-medium outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring">
          {label}<Icon aria-hidden className={cn("size-3.5", !active && "opacity-40")} />
        </button>
      </TableHead>
    )
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-end gap-3">
        <div className="flex min-w-48 flex-1 flex-col gap-1.5">
          <Label htmlFor="stock-search" className="text-xs text-muted-foreground">종목 검색</Label>
          <div className="relative">
            <IconSearch aria-hidden className="pointer-events-none absolute top-1/2 left-2 size-3.5 -translate-y-1/2 text-muted-foreground" />
            <Input id="stock-search" type="search" value={query} disabled={!ready} onChange={(e) => setQuery(e.target.value)} placeholder="종목명 또는 코드" className="ps-7" />
          </div>
        </div>
        <div className="flex min-w-0 flex-col gap-1.5">
          <span id="stock-industry-label" className="text-xs text-muted-foreground">업종</span>
          <Select value={industry ?? "all"} disabled={!ready} onValueChange={(v) => onIndustry(!v || v === "all" ? null : String(v))}
            items={[{ value: "all", label: "모든 업종" }, ...industries.map((name) => ({ value: name, label: name }))]}>
            <SelectTrigger aria-labelledby="stock-industry-label" className="max-w-64 min-w-40"><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value="all">모든 업종</SelectItem>
              {industries.map((name) => <SelectItem key={name} value={name}>{name}</SelectItem>)}
            </SelectContent>
          </Select>
        </div>
      </div>

      <p className="text-xs text-muted-foreground tabular-nums" aria-live="polite">
        {num(count)}종목{!ready && (failed ? ". 전체 목록을 불러오지 못해 상위 종목만 보여 줍니다. 새로고침해 주세요." : ". 전체 목록을 불러오는 중")}
      </p>

      {visible.length === 0 ? (
        <Empty className="border">
          <EmptyHeader>
            <EmptyTitle>조건에 맞는 종목이 없습니다</EmptyTitle>
            <EmptyDescription>검색어를 지우거나 업종을 모든 업종으로 바꿔 보세요.</EmptyDescription>
          </EmptyHeader>
        </Empty>
      ) : (
        <>
          <div className="hidden rounded-xl border md:block">
            <Table>
              <TableCaption className="sr-only">{market === "KR" ? "국내" : "미국"} 종목의 상대강도 순위</TableCaption>
              <TableHeader>
                <TableRow>
                  <TableHead scope="col">종목</TableHead>
                  <TableHead scope="col">업종</TableHead>
                  {head("rs", "RS")}
                  {head("rs_weighted", "가중 RS")}
                  <TableHead scope="col" title="12개월, 6개월, 3개월, 1개월 RS">기간별 RS</TableHead>
                  {COLUMNS.map((c) => head(c.key, c.label))}
                </TableRow>
              </TableHeader>
              <TableBody>
                {visible.map((s) => (
                  <TableRow key={s.ticker}>
                    <th scope="row" className="max-w-64 truncate p-2 text-left font-medium" title={s.name}>
                      <StockName name={s.name} ticker={s.ticker} linked={linked.has(s.ticker)} /> {held.has(s.ticker) && <Held />}
                    </th>
                    <TableCell className="max-w-40 truncate text-muted-foreground" title={s.industry ?? undefined}>{s.industry ?? "분류 없음"}</TableCell>
                    <TableCell className="text-right text-sm font-semibold">{s.rs}</TableCell>
                    <TableCell className="text-right text-sm">{s.rs_weighted ?? "–"}</TableCell>
                    <TableCell><RsPath s={s} /></TableCell>
                    <TableCell className="text-right"><Change s={s} /></TableCell>
                    <TableCell className="text-right"><Signed value={s.return_1m} /></TableCell>
                    <TableCell className="text-right"><Signed value={s.return_3m} /></TableCell>
                    <TableCell className="text-right"><Signed value={s.return_12m} /></TableCell>
                    <TableCell className="text-right"><Signed value={s.from_high} /></TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
          <ul className="flex flex-col divide-y rounded-xl border md:hidden" aria-label="종목 상대강도 순위">
            {visible.map((s) => (
              <li key={s.ticker} className="flex flex-col gap-1.5 p-3 text-sm">
                <div className="flex items-baseline justify-between gap-2">
                  <span className="min-w-0 font-medium"><StockName name={s.name} ticker={s.ticker} linked={linked.has(s.ticker)} /> {held.has(s.ticker) && <Held />}</span>
                  <span className="font-semibold tabular-nums">{s.rs}</span>
                </div>
                <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
                  <span>가중 RS <span className="tabular-nums text-foreground">{s.rs_weighted ?? "–"}</span></span>
                  <span className="inline-flex items-center gap-2">기간별 RS <RsPath s={s} /></span>
                </div>
                <div className="flex flex-wrap gap-x-3 gap-y-1 text-xs text-muted-foreground">
                  <span>{s.industry ?? "분류 없음"}</span><span>한 달 변화 <Change s={s} /></span><span>1개월 <Signed value={s.return_1m} /></span><span>3개월 <Signed value={s.return_3m} /></span>
                </div>
              </li>
            ))}
          </ul>
          {pages > 1 && (
            <nav aria-label="종목 순위 페이지" className="flex items-center justify-between gap-2 text-xs">
              <Button variant="outline" size="sm" disabled={current === 0} onClick={() => setPaged({ view, page: current - 1 })}>이전</Button>
              <span className="tabular-nums text-muted-foreground">{current + 1} / {pages} 페이지</span>
              <Button variant="outline" size="sm" disabled={!ready || current >= pages - 1} onClick={() => setPaged({ view, page: current + 1 })}>다음</Button>
            </nav>
          )}
        </>
      )}
    </div>
  )
}
