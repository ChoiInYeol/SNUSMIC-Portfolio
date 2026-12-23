"use client"

import { Badge } from "@workspace/ui/components/badge"
import { Button } from "@workspace/ui/components/button"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@workspace/ui/components/select"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import { cn } from "@workspace/ui/lib/utils"
import { useState } from "react"

import { LiveStopScale, Tick, useFreshQuotes } from "@/components/live/live"
import { IndustryLink } from "@/components/market/industry-link"
import { Signed } from "@/components/signed"
import { SortHead } from "@/components/sort-head"
import { StockName } from "@/components/stock/stock-name"
import { moveOf, roomTo } from "@/lib/book"
import { date, krw, num, pct, price } from "@/lib/format"
import type { HeldShare } from "@/lib/holdings"
import { useQueryState } from "@/lib/query"

/** `owned` is set for the paper account, which holds whole shares. */
export type HoldingRow = HeldShare & { owned?: { shares: number; value: number; pnl: number } }

const SORTS = {
  weight: { head: "비중", text: "비중 큰 순" },
  day: { head: "하루", text: "하루 상승률 순" },
  return: { head: "수익률", text: "수익률 높은 순" },
  room: { head: "손절까지", text: "손절가 가까운 순" },
} as const
type SortKey = keyof typeof SORTS
// Fixed widths, so that a new price never moves a column; the names get what is left.
const WIDTH: Record<SortKey, string> = { weight: "w-18", day: "w-18", return: "w-20", room: "w-40" }
const KEYS = Object.keys(SORTS) as SortKey[]
const isKey = (key: string): key is SortKey => key in SORTS

const won = (value: number) => <span className={value > 0 ? "text-up" : value < 0 ? "text-down" : undefined}>{value > 0 && "+"}{krw(value)}</span>

/** Shares held, at the latest prices: a sortable table, and cards on a phone. `param` keeps the order in the address; "weight-" sorts the other way. */
export function Holdings({ rows, usdkrw, caption, param, cards, lines = rows.length }: {
  rows: HoldingRow[]; usdkrw: number; caption: string; param: string
  /** How many are shown at first, on a phone and in the table; the rest is one press away. */
  cards: number; lines?: number
}) {
  const quotes = useFreshQuotes([...rows.map((r) => r.ticker), "USDKRW"])
  const [sort, setSort] = useQueryState(param, "weight"), [all, setAll] = useState(false)
  const reversed = sort.endsWith("-"), asked = sort.replace("-", ""), key = isKey(asked) ? asked : "weight"

  const live = rows.map((r) => {
    const quote = quotes[r.ticker], { since } = moveOf(r, quotes, usdkrw), now = quote?.price ?? r.price
    return {
      ...r, now, day: quote?.previous ? (quote.price / quote.previous - 1) * 100 : null, return: ((1 + r.return_pct / 100) * since - 1) * 100,
      weight: r.weight_pct, room: r.stop == null || r.leaving ? null : roomTo(r.stop, now),
      owned: r.owned && { ...r.owned, value: r.owned.value * since, pnl: r.owned.pnl + r.owned.value * (since - 1) },
    }
  }).sort((a, b) => {
    const [x, y] = [a[key], b[key]]
    if (x == null || y == null) return Number(x == null) - Number(y == null)
    return (key === "room" ? x - y : y - x) * (reversed ? -1 : 1)
  })
  const account = rows.some((r) => r.owned)
  const head = (column: SortKey) => (
    <SortHead key={column} className={WIDTH[column]} label={SORTS[column].head} onSort={() => setSort(column === key && !reversed ? `${column}-` : column)}
      sorted={column !== key ? null : (column === "room") === reversed ? "descending" : "ascending"} />
  )

  return (
    <div className="flex flex-col gap-2">
      <div className="self-end md:hidden">
        <Select value={key} onValueChange={(value) => value && setSort(String(value))} items={KEYS.map((k) => ({ value: k, label: SORTS[k].text }))}>
          <SelectTrigger aria-label="정렬" className="min-w-36"><SelectValue /></SelectTrigger>
          <SelectContent>{KEYS.map((k) => <SelectItem key={k} value={k}>{SORTS[k].text}</SelectItem>)}</SelectContent>
        </Select>
      </div>

      <div className="hidden rounded-xl border md:block">
        <Table className="table-fixed">
          <TableCaption className="sr-only">{caption}</TableCaption>
          <TableHeader>
            <TableRow>
              <TableHead scope="col">종목</TableHead>
              {!account && <TableHead scope="col" className="hidden w-36 lg:table-cell">업종</TableHead>}
              {account && <TableHead scope="col" className="w-18 text-right">수량</TableHead>}
              <TableHead scope="col" className="w-22 text-right">현재가</TableHead>
              {head("day")}
              {account && <TableHead scope="col" className="hidden w-22 text-right lg:table-cell">평가액</TableHead>}
              {account && <TableHead scope="col" className="hidden w-22 text-right lg:table-cell">평가손익</TableHead>}
              {head("return")}
              {head("weight")}
              {head("room")}
              {!account && <TableHead scope="col" className="hidden w-22 text-right lg:table-cell">손절가</TableHead>}
              {!account && <TableHead scope="col" className="hidden w-22 text-right xl:table-cell">매수가</TableHead>}
              {!account && <TableHead scope="col" className="hidden w-18 text-right xl:table-cell">매수일</TableHead>}
            </TableRow>
          </TableHeader>
          <TableBody>
            {live.slice(0, all ? undefined : lines).map((r) => (
              <TableRow key={`${r.market}-${r.ticker}`}>
                <th scope="row" className="truncate p-2 text-left font-medium"><StockName name={r.name} ticker={r.ticker} /></th>
                {!account && <TableCell className="hidden truncate lg:table-cell"><IndustryLink market={r.market} name={r.industry} stage={r.stage} /></TableCell>}
                {r.owned && <TableCell className="text-right">{num(r.owned.shares)}주</TableCell>}
                <TableCell className="text-right whitespace-nowrap"><Tick value={r.now}>{price(r.now, r.market)}</Tick></TableCell>
                <TableCell className="text-right"><Tick value={r.day}><Signed value={r.day} /></Tick></TableCell>
                {r.owned && <TableCell className="hidden text-right whitespace-nowrap lg:table-cell"><Tick value={r.owned.value}>{krw(r.owned.value)}</Tick></TableCell>}
                {r.owned && <TableCell className="hidden text-right whitespace-nowrap lg:table-cell"><Tick value={r.owned.pnl}>{won(r.owned.pnl)}</Tick></TableCell>}
                <TableCell className="text-right font-semibold"><Tick value={r.return}><Signed value={r.return} /></Tick></TableCell>
                <TableCell className="text-right">{pct(r.weight, 1, false)}</TableCell>
                <TableCell className="text-right">{r.leaving ? <Badge variant="outline">매도 대기</Badge> : r.stop == null ? "–" : <LiveStopScale ticker={r.ticker} stop={r.stop} close={r.price} />}</TableCell>
                {!account && <TableCell className="hidden text-right whitespace-nowrap lg:table-cell">{price(r.stop, r.market)}</TableCell>}
                {!account && <TableCell className="hidden text-right whitespace-nowrap text-muted-foreground xl:table-cell">{price(r.entry_price, r.market)}</TableCell>}
                {!account && <TableCell className="hidden text-right whitespace-nowrap text-muted-foreground xl:table-cell">{date(r.entry_date).slice(2)}</TableCell>}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>

      <ul className="flex flex-col divide-y rounded-xl border bg-card md:hidden" aria-label={caption}>
        {live.slice(0, all ? undefined : cards).map((r) => (
          <li key={`${r.market}-${r.ticker}`} className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-3 gap-y-1.5 px-4 py-3 text-xs text-muted-foreground">
            <span className="min-w-0 truncate text-sm font-medium text-foreground"><StockName name={r.name} ticker={r.ticker} /></span>
            <span className="flex items-baseline justify-end gap-2 text-sm text-foreground">
              <Tick value={r.now}>{price(r.now, r.market)}</Tick>
              <Tick value={r.day} className="min-w-12 text-right font-semibold"><Signed value={r.day} /></Tick>
            </span>
            <span className="min-w-0 truncate">{r.owned ? <span className="tabular-nums">{num(r.owned.shares)}주, {krw(r.owned.value)}</span> : <IndustryLink market={r.market} name={r.industry} stage={r.stage} />}</span>
            <span className="text-right tabular-nums">비중 {pct(r.weight, 1, false)}</span>
            <span className="tabular-nums">수익률 <Tick value={r.return}><Signed value={r.return} className="font-semibold" /></Tick>{r.owned && <> ({won(r.owned.pnl)})</>}</span>
            <span className="text-right">{r.leaving ? <Badge variant="outline">매도 대기</Badge> : r.stop != null && <>손절까지 <LiveStopScale ticker={r.ticker} stop={r.stop} close={r.price} className="text-foreground [&>span:first-child]:w-10 [&>span:last-child]:w-11" /></>}</span>
          </li>
        ))}
      </ul>

      {rows.length > cards && (
        <Button variant="ghost" size="sm" className={cn("self-start", lines >= rows.length && "md:hidden")} aria-expanded={all} onClick={() => setAll((open) => !open)}>
          {all ? "접기" : <>나머지 {rows.length - cards}종목 보기</>}
        </Button>
      )}
    </div>
  )
}
