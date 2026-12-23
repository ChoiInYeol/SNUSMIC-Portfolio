import { Badge } from "@workspace/ui/components/badge"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import { cn } from "@workspace/ui/lib/utils"

import { LiveStopScale, Tick } from "@/components/live/live"
import { IndustryLink } from "@/components/market/industry-link"
import { Held } from "@/components/market/stage"
import { Signed } from "@/components/signed"
import { StockName } from "@/components/stock/stock-name"
import { num, pct, price } from "@/lib/format"
import { monthDay } from "@/lib/moments"
import type { Market, Stage } from "@/lib/schemas"
import { thin, type Basis, type Sized } from "@/lib/sizing"

export type Candidate = {
  market: Market; ticker: string; name: string; price: number
  /** The day of the close that `price` is. */
  closed: string
  stop: number | null; weight_pct: number; rs: number | null; industry: string | null; stage: Stage | null
  why: string | null; held: boolean; traded_krw: number | null
}
type Row = Sized<Candidate>

const Shares = ({ row }: { row: Row }) => row.shares ? <Tick value={row.shares}>{num(row.shares)}주</Tick> : <span className="text-sm font-normal text-muted-foreground">1주 미만</span>
const Loss = ({ row }: { row: Row }) => (row.loss_krw && row.loss_krw > 0 ? <>손절 시 <span className="text-down">-{num(row.loss_krw)}원</span></> : null)
const Place = ({ row, className }: { row: Row; className?: string }) => (row.industry || row.rs != null) && (
  <span className={cn("flex min-w-0 gap-2 text-muted-foreground", className)}><IndustryLink market={row.market} name={row.industry} stage={row.stage} className="truncate" />{row.rs != null && <span className="shrink-0 tabular-nums">RS {row.rs}</span>}</span>
)
const Why = ({ row }: { row: Row }) => <>{row.why}{thin(row) && <>{row.why && ", "}거래가 적어 나눠 매수</>}</>
/** How far it has moved since the close that chose it; until that is known, which close this is. */
const Moved = ({ row, basis }: { row: Row; basis: Basis }) => row.moved === null ? <>{monthDay(row.closed)} 종가</> : <>{basis === "now" ? "종가 대비" : "지금"} <Tick value={row.moved}><Signed value={row.moved} /></Tick></>

/** What to buy and how many: a table, and cards on a phone. A column that would be empty for the whole list is left out. */
export function OrderTable({ rows, basis, caption }: { rows: Row[]; basis: Basis; caption: string }) {
  const stops = rows.some((r) => r.stop != null), shares = rows.some((r) => r.industry || r.rs != null)
  return (
    <>
      <div className="hidden md:block">
        <Table className="table-fixed">
          <TableCaption className="sr-only">{caption}</TableCaption>
          <TableHeader>
            <TableRow>
              <TableHead scope="col" className="ps-4">종목</TableHead>
              {shares && <TableHead scope="col" className="hidden w-44 lg:table-cell">업종</TableHead>}
              {shares && <TableHead scope="col" className="hidden w-12 text-right lg:table-cell">RS</TableHead>}
              <TableHead scope="col" className="w-32 text-right">가격</TableHead>
              <TableHead scope="col" className="w-16 text-right">비중</TableHead>
              {stops && <TableHead scope="col" className="w-40 text-right">손절가까지</TableHead>}
              <TableHead scope="col" className="w-36 pe-4 text-right">매수 수량</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map((r) => (
              <TableRow key={`${r.market}-${r.ticker}`}>
                <th scope="row" className="py-2.5 ps-4 pe-2 text-left font-normal">
                  <span className="flex items-center gap-1.5 text-sm font-medium"><span className="truncate"><StockName name={r.name} ticker={r.ticker} /></span>{r.held && <Held />}{r.below && <Badge variant="destructive">손절가 아래</Badge>}</span>
                  <Place row={r} className="lg:hidden" />
                  <span className="block truncate text-muted-foreground"><Why row={r} /></span>
                </th>
                {shares && <TableCell className="hidden truncate lg:table-cell"><IndustryLink market={r.market} name={r.industry} stage={r.stage} /></TableCell>}
                {shares && <TableCell className="hidden text-right lg:table-cell">{num(r.rs)}</TableCell>}
                <TableCell className="text-right whitespace-nowrap"><Tick value={r.price}>{price(r.price, r.market)}</Tick><span className="block text-muted-foreground"><Moved row={r} basis={basis} /></span></TableCell>
                <TableCell className="text-right">{pct(r.weight_pct, r.weight_pct % 1 ? 1 : 0, false)}</TableCell>
                {stops && <TableCell className="text-right whitespace-nowrap">{r.stop != null && <LiveStopScale ticker={r.ticker} stop={r.stop} close={r.close} />}<span className="block text-muted-foreground"><Loss row={r} /></span></TableCell>}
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
              <span className="flex min-w-0 flex-col gap-0.5">
                <span className="flex items-center gap-1.5 text-sm font-medium text-foreground"><span className="truncate"><StockName name={r.name} ticker={r.ticker} /></span>{r.held && <Held />}</span>
                <Place row={r} />
                <span><Why row={r} /></span>
              </span>
              <span className="flex shrink-0 flex-col items-end tabular-nums"><span className="text-lg leading-tight font-semibold text-foreground"><Shares row={r} /></span>{r.shares > 0 && `${num(r.cost_krw)}원`}</span>
            </span>
            <span className="tabular-nums"><Tick value={r.price}>{price(r.price, r.market)}</Tick>, <Moved row={r} basis={basis} /></span>
            {r.stop != null && <span className="flex items-center gap-3 tabular-nums"><span>손절가 {price(r.stop, r.market)}</span>{r.below ? <Badge variant="destructive">지금 손절가 아래</Badge> : <span><Loss row={r} /></span>}</span>}
          </li>
        ))}
      </ul>
    </>
  )
}
