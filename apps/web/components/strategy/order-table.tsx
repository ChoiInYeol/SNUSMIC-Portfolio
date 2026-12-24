import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"

import { Tick } from "@/components/live/live"
import { IndustryLink } from "@/components/market/industry-link"
import { Signed } from "@/components/signed"
import { StockName } from "@/components/stock/stock-name"
import { num, pct, price } from "@/lib/format"
import { monthDay } from "@/lib/moments"
import type { Ideas, Stage } from "@/lib/schemas"
import { thin, type Basis, type Sized } from "@/lib/sizing"

export type Candidate = Ideas["items"][number] & { industry: string | null; stage: Stage | null }
type Row = Sized<Candidate>

const Shares = ({ row }: { row: Row }) => row.shares ? <Tick value={row.shares}>{num(row.shares)}주</Tick> : <span className="text-sm font-normal text-muted-foreground">1주 미만</span>
/** How far it has moved since the close that chose it; until that is known, which close this is. */
const Moved = ({ row, basis }: { row: Row; basis: Basis }) => row.moved === null ? <>{monthDay(row.quote_date)} 종가</> : <>{basis === "now" ? "종가 대비" : "지금"} <Tick value={row.moved}><Signed value={row.moved} /></Tick></>
const Name = ({ row }: { row: Row }) => (
  <>
    <span className="block truncate text-sm font-medium text-foreground"><StockName name={row.name} ticker={row.ticker} /></span>
    {(row.industry || row.rs != null) && <span className="flex min-w-0 gap-2"><IndustryLink market={row.market} name={row.industry} stage={row.stage} className="truncate" />{row.rs != null && <span className="shrink-0 tabular-nums">RS {row.rs}</span>}</span>}
    <span className="block truncate">{row.reason}{thin(row) && ", 거래가 적어 나눠 매수"}</span>
  </>
)

/** What to hold and how many shares of it: a table, and cards on a phone. */
export function OrderTable({ rows, basis, caption }: { rows: Row[]; basis: Basis; caption: string }) {
  return (
    <>
      <div className="hidden md:block">
        <Table className="table-fixed">
          <TableCaption className="sr-only">{caption}</TableCaption>
          <TableHeader>
            <TableRow>
              <TableHead scope="col" className="ps-4">종목</TableHead>
              <TableHead scope="col" className="w-32 text-right">가격</TableHead>
              <TableHead scope="col" className="w-20 text-right">비중</TableHead>
              <TableHead scope="col" className="w-40 pe-4 text-right">수량</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map((r) => (
              <TableRow key={`${r.market}-${r.ticker}`}>
                <th scope="row" className="py-2 ps-4 pe-2 text-left font-normal text-muted-foreground"><Name row={r} /></th>
                <TableCell className="text-right whitespace-nowrap"><Tick value={r.price}>{price(r.price, r.market)}</Tick><span className="block text-muted-foreground"><Moved row={r} basis={basis} /></span></TableCell>
                <TableCell className="text-right">{pct(r.weight_pct, r.weight_pct % 1 ? 1 : 0, false)}</TableCell>
                <TableCell className="pe-4 text-right whitespace-nowrap"><span className="text-lg leading-tight font-semibold"><Shares row={r} /></span>{r.shares > 0 && <span className="block text-muted-foreground">{num(r.cost_krw)}원</span>}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      <ul className="flex flex-col divide-y md:hidden" aria-label={caption}>
        {rows.map((r) => (
          <li key={`${r.market}-${r.ticker}`} className="flex flex-col gap-1 px-4 py-3 text-xs text-muted-foreground">
            <span className="flex items-start justify-between gap-3">
              <span className="min-w-0"><Name row={r} /></span>
              <span className="flex shrink-0 flex-col items-end tabular-nums"><span className="text-lg leading-tight font-semibold text-foreground"><Shares row={r} /></span>{r.shares > 0 && `${num(r.cost_krw)}원`}</span>
            </span>
            <span className="flex flex-wrap justify-between gap-x-3 tabular-nums"><span><Tick value={r.price}>{price(r.price, r.market)}</Tick>, <Moved row={r} basis={basis} /></span><span>비중 {pct(r.weight_pct, r.weight_pct % 1 ? 1 : 0, false)}</span></span>
          </li>
        ))}
      </ul>
    </>
  )
}
