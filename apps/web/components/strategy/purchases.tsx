"use client"

import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import { useRef, useState } from "react"

import { Tick, useFreshQuotes } from "@/components/live/live"
import { ShowAll } from "@/components/market/show-all"
import { Signed } from "@/components/signed"
import { StockName } from "@/components/stock/stock-name"
import { date, price } from "@/lib/format"
import type { Purchase } from "@/lib/schemas"
import { dayBy, fundOf, upToNow, type Levels } from "@/lib/signals"

const FIRST = 10
const DAY = "w-24 text-right", FIGURE = "w-24 text-right text-sm"

/** `leaving`: it is sold at the next open. */
export type PurchaseRow = Purchase & { leaving?: boolean }
const stateOf = (r: PurchaseRow) => (r.status === "waiting" ? "편입 예정" : r.leaving ? "편출 예정" : "보유 중")

/**
 * Shares of a strategy's portfolio beside an ETF of their index, either those it holds, at the price now, or those it has
 * sold: a table, and cards on a phone.
 */
export function Purchases({ rows: published, sold = false, asOf, levels }: { rows: PurchaseRow[]; sold?: boolean; /** The last close. */ asOf: string; levels: Levels }) {
  const [all, setAll] = useState(false), list = useRef<HTMLDivElement>(null), indexes = [...new Set(published.map((r) => r.index))]
  const quotes = useFreshQuotes(sold ? [] : [...published.map((r) => r.ticker), ...indexes, "USDKRW"]), rows = published.map((r) => upToNow(r, quotes, levels)), shown = all ? rows : rows.slice(0, FIRST)
  const id = (r: Purchase) => `${r.market}-${r.ticker}-${r.day}`, returned = sold ? "실현 수익률" : "현재 수익률", label = sold ? "편출 종목의 실현 수익률" : "보유 종목의 현재 수익률"
  return (
    <div ref={list} className="flex flex-col gap-3">
      <div className="hidden rounded-xl border md:block">
        <Table className="table-fixed">
          <TableCaption className="sr-only">{label}</TableCaption>
          <TableHeader>
            <TableRow>
              <TableHead scope="col">종목</TableHead>
              <TableHead scope="col" className={DAY}>편입일</TableHead>
              <TableHead scope="col" className={DAY}>편입가</TableHead>
              <TableHead scope="col" className={DAY}>{sold ? "편출일" : "상태"}</TableHead>
              <TableHead scope="col" className={DAY}>{sold ? "편출가" : "현재가"}</TableHead>
              <TableHead scope="col" className={DAY}>{returned}</TableHead>
              <TableHead scope="col" className="w-28 text-right">벤치마크{indexes.length === 1 && <span className="block text-xs font-normal text-muted-foreground">{fundOf(indexes[0]!)}</span>}</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {shown.map((r) => (
              <TableRow key={id(r)}>
                <th scope="row" className="truncate p-2 text-left text-sm font-medium"><StockName name={r.name} ticker={r.ticker} /></th>
                <TableCell className={DAY}>{date(r.entry_date)}</TableCell>
                <TableCell className={DAY}>{price(r.price, r.market)}</TableCell>
                <TableCell className={DAY}>{sold ? date(r.exit_date) : <span className="text-muted-foreground">{stateOf(r)}</span>}</TableCell>
                <TableCell className={DAY}><Tick value={r.last}>{price(r.last, r.market)}</Tick></TableCell>
                <TableCell className={FIGURE}><Tick value={r.return_pct} className="font-semibold"><Signed value={r.return_pct} /></Tick></TableCell>
                <TableCell className="w-28 text-right text-sm"><Tick value={r.index_pct}><Signed value={r.index_pct} /></Tick>{indexes.length > 1 && <span className="block text-xs text-muted-foreground">{fundOf(r.index)}</span>}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      <ul className="flex flex-col divide-y rounded-xl border bg-card md:hidden" aria-label={label}>
        {shown.map((r) => (
          <li key={id(r)} className="flex items-center justify-between gap-3 px-4 py-2.5 text-sm">
            <span className="flex min-w-0 flex-col">
              <span className="truncate font-medium"><StockName name={r.name} ticker={r.ticker} /></span>
              <span className="text-xs/relaxed text-muted-foreground tabular-nums">
                {r.entry_date && <span className="block">편입 {dayBy(r.entry_date, asOf)}, {price(r.price, r.market)}</span>}
                {r.exit_date ? <span className="block">편출 {dayBy(r.exit_date, asOf)}, {price(r.last, r.market)}</span> : (r.leaving || r.status === "waiting") && <span className="block">{stateOf(r)}</span>}
              </span>
            </span>
            {r.return_pct !== null && (
              <span className="flex shrink-0 flex-col items-end">
                <Tick value={r.return_pct} className="font-semibold"><Signed value={r.return_pct} /></Tick>
                <span className="text-xs text-muted-foreground">{fundOf(r.index)} <Signed value={r.index_pct} /></span>
              </span>
            )}
          </li>
        ))}
      </ul>
      {rows.length > FIRST && <ShowAll list={list} first={FIRST} label={`${rows.length}개 모두 보기`} all={all} onAll={setAll} />}
    </div>
  )
}
