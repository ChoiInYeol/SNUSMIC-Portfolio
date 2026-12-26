import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"

import { Tick } from "@/components/live/live"
import { IndustryLink } from "@/components/market/industry-link"
import { Signed } from "@/components/signed"
import { StockName } from "@/components/stock/stock-name"
import { num, price } from "@/lib/format"
import type { Candidate } from "@/lib/data"
import { monthDay } from "@/lib/moments"
import { groupsOf, reasonOf, thin, weightText, type Basis, type Group, type Sized } from "@/lib/sizing"

type Row = Sized<Candidate>

const idOf = (row: Row) => `${row.market}-${row.ticker}`
const Shares = ({ row }: { row: Row }) => row.shares ? <Tick value={row.shares}>{num(row.shares)}주</Tick> : <span className="text-sm font-normal text-muted-foreground">1주 미만</span>
/** Which close chose it, and how far it has moved since. */
const Moved = ({ row, basis }: { row: Row; basis: Basis }) => (
  <>{monthDay(row.quote_date)} 종가{row.moved !== null && <>{basis === "now" ? " 대비" : ", 지금"} <Tick value={row.moved}><Signed value={row.moved} /></Tick></>}</>
)
const Reason = ({ row }: { row: Row }) => <>{reasonOf(row)}{thin(row) && ", 거래가 적어 나눠 매수"}</>
const GroupName = ({ group }: { group: Group<Row> }) => (
  <span className="flex flex-wrap items-baseline gap-x-2">
    <span className="text-sm font-semibold text-foreground">{group.name} {weightText(group.weight)}</span>
    <span className="font-normal text-muted-foreground">{group.key === "FUNDS" ? "미국 주식, 채권, 금, 원자재 ETF에 나눠 담습니다." : `${group.items.length}종목`}</span>
  </span>
)

/** What to hold and how many shares of it, by country with the funds last: a table, and cards on a phone. */
export function OrderTable({ rows, basis, byRank, caption }: { rows: Row[]; basis: Basis; byRank: boolean; caption: string }) {
  const placeOf = (r: Row) => (byRank ? r.rank && `${r.rank}위` : r.rs), groups = groupsOf(rows), ranked = rows.some((r) => r.rs !== null), columns = ranked ? 7 : 5
  return (
    <>
      <div className="hidden md:block">
        <Table>
          <TableCaption className="sr-only">{caption}</TableCaption>
          <TableHeader>
            <TableRow>
              <TableHead scope="col" className="ps-5">종목</TableHead>
              {ranked && <TableHead scope="col">업종</TableHead>}
              {ranked && <TableHead scope="col" className="text-right">{byRank ? "지금 순위" : "RS"}</TableHead>}
              <TableHead scope="col" className="w-44 text-right">{basis === "now" ? "현재가" : "종가"}</TableHead>
              <TableHead scope="col" className="w-24 text-right">비중</TableHead>
              <TableHead scope="col" className="w-28 text-right">수량</TableHead>
              <TableHead scope="col" className="w-36 pe-5 text-right">금액</TableHead>
            </TableRow>
          </TableHeader>
          {groups.map((group) => (
            <TableBody key={group.key} className="border-b last:border-b-0">
              <TableRow className="bg-muted/50 hover:bg-muted/50"><th scope="rowgroup" colSpan={columns} className="px-5 py-2 text-left"><GroupName group={group} /></th></TableRow>
              {group.items.map((r) => (
                <TableRow key={idOf(r)}>
                  <th scope="row" className="py-2.5 ps-5 pe-2 text-left font-normal text-muted-foreground">
                    <span className="block text-sm font-medium text-foreground"><StockName name={r.name} ticker={r.ticker} /></span>
                    <Reason row={r} />
                  </th>
                  {ranked && <TableCell className="max-w-48 truncate text-muted-foreground">{r.industry && <IndustryLink market={r.market} name={r.industry} stage={r.stage} />}</TableCell>}
                  {ranked && <TableCell className="text-right text-sm">{placeOf(r)}</TableCell>}
                  <TableCell className="text-right"><Tick value={r.price} className="text-sm">{price(r.price, r.market)}</Tick><span className="block text-muted-foreground"><Moved row={r} basis={basis} /></span></TableCell>
                  <TableCell className="text-right text-sm">{weightText(r.weight_pct)}</TableCell>
                  <TableCell className="text-right text-lg font-semibold"><Shares row={r} /></TableCell>
                  <TableCell className="pe-5 text-right text-sm">{r.shares > 0 && `${num(r.cost_krw)}원`}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          ))}
        </Table>
      </div>
      <div className="md:hidden">
        {groups.map((group) => (
          <section key={group.key} aria-label={group.name}>
            <h3 className="border-b bg-muted/50 px-4 py-2 text-xs"><GroupName group={group} /></h3>
            <ul className="divide-y border-b last:border-b-0">
              {group.items.map((r) => (
                <li key={idOf(r)} className="grid grid-cols-[minmax(0,1fr)_auto] gap-x-3 px-4 py-3 text-xs/relaxed text-muted-foreground">
                  <span className="truncate text-sm font-medium text-foreground"><StockName name={r.name} ticker={r.ticker} /></span>
                  <span className="text-right text-lg/6 font-semibold text-foreground tabular-nums"><Shares row={r} /></span>
                  <span className="text-pretty"><Reason row={r} /></span>
                  <span className="text-right tabular-nums">{r.shares > 0 && `${num(r.cost_krw)}원`}</span>
                  <span className="tabular-nums"><Tick value={r.price}>{price(r.price, r.market)}</Tick>, <Moved row={r} basis={basis} /></span>
                  <span className="text-right tabular-nums">비중 {weightText(r.weight_pct)}{placeOf(r) && `, ${byRank ? "지금" : "RS"} ${placeOf(r)}`}</span>
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
    </>
  )
}
