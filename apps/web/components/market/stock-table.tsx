"use client"

import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import { cn } from "@workspace/ui/lib/utils"

import { LiveDayChange, LivePrice } from "@/components/live/live"
import { IndustryLink } from "@/components/market/industry-link"
import { Held } from "@/components/market/stage"
import { Signed } from "@/components/signed"
import { SortHead } from "@/components/sort-head"
import { StockName } from "@/components/stock/stock-name"
import { num, pct } from "@/lib/format"
import { measure, type Listed, type Marks, type MeasureKey, type Sort } from "@/lib/screen"

/** One figure of a share, the way its kind is read: moves carry a sign, a place near the top stands out. */
function Figure({ s, of }: { s: Listed; of: MeasureKey }) {
  const value = measure(of).of(s)
  if (value == null) return <span className="text-muted-foreground">–</span>
  if (of === "rs") return <span className="font-semibold">{value}</span>
  if (of === "rise") return <span className={cn(value > 0 ? "text-up" : value < 0 ? "text-down" : "text-muted-foreground")}>{value > 0 ? "+" : value < 0 ? "-" : ""}{Math.abs(value)}</span>
  if (of === "size") return <>{num(value)}위</>
  if (of === "high") return value > -0.05 ? <span className="font-semibold">신고가</span> : <>{pct(value)}</>
  return measure(of).unit === "상위" ? <span className={value <= 20 ? "font-semibold" : "text-muted-foreground"}>{value}%</span> : <Signed value={value} />
}

function StockMarks({ ticker, marks }: { ticker: string; marks: Marks }) {
  const idea = marks.ideas.get(ticker)
  return (
    <span className="inline-flex items-center gap-1 align-middle font-normal">
      {marks.held.has(ticker) && <Held />}
      {idea && <span className="shrink-0 rounded-sm bg-secondary px-1 py-0.5 text-[0.65rem] leading-none font-medium">{idea}</span>}
      {marks.reports.has(ticker) && <span className="text-[0.65rem] text-muted-foreground">리포트</span>}
    </span>
  )
}

type Props = {
  stocks: Listed[]
  columns: MeasureKey[]
  marks: Marks
  sort: Sort
  onSort: (key: MeasureKey) => void
  label: string
  /** Left out on an industry's own page. */
  industry?: boolean
  /** The shape of each share's year, where the page knows it. */
  shape?: { title: string; draw: (s: Listed) => React.ReactNode }
}

/** Shares with live prices: a table from md up, cards below it. */
export function StockTable({ stocks, columns, marks, sort, onSort, label, industry = true, shape }: Props) {
  const place = (key: MeasureKey) => (measure(key).unit === "상위" ? "상위" : undefined)
  return (
    <>
      <div className="hidden rounded-xl border md:block">
        <Table>
          <TableCaption className="sr-only">{label}</TableCaption>
          <TableHeader>
            <TableRow>
              <TableHead scope="col">종목</TableHead>
              {industry && <TableHead scope="col">업종</TableHead>}
              <TableHead scope="col" className="text-end">현재가</TableHead>
              <TableHead scope="col" className="text-end">등락률</TableHead>
              {shape && <TableHead scope="col" className="ps-6">{shape.title}</TableHead>}
              {columns.map((key) => (
                <SortHead key={key} label={measure(key).short} detail={place(key)} desc={sort.key === key ? sort.desc : null} onSort={() => onSort(key)} />
              ))}
            </TableRow>
          </TableHeader>
          <TableBody>
            {stocks.map((s) => (
              <TableRow key={s.ticker}>
                <th scope="row" className="max-w-60 truncate p-2 text-start font-medium" title={s.name}><StockName name={s.name} ticker={s.ticker} /> <StockMarks ticker={s.ticker} marks={marks} /></th>
                {industry && <TableCell className="max-w-36 truncate text-muted-foreground" title={s.industry ?? undefined}><IndustryLink market={s.market} name={s.industry} /></TableCell>}
                <TableCell className="text-end"><LivePrice ticker={s.ticker} market={s.market} close={null} /></TableCell>
                <TableCell className="text-end"><LiveDayChange ticker={s.ticker} /></TableCell>
                {shape && <TableCell className="ps-6">{shape.draw(s)}</TableCell>}
                {columns.map((key) => <TableCell key={key} className={cn("text-end", key === "rs" && "text-sm")}><Figure s={s} of={key} /></TableCell>)}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      <ul className="flex flex-col divide-y rounded-xl border md:hidden" aria-label={label}>
        {stocks.map((s) => (
          <li key={s.ticker} className="flex flex-col gap-2 p-3">
            <div className="flex items-baseline justify-between gap-3 text-sm">
              <span className="min-w-0 font-medium"><StockName name={s.name} ticker={s.ticker} /> <StockMarks ticker={s.ticker} marks={marks} /></span>
              <span className="shrink-0 tabular-nums"><LivePrice ticker={s.ticker} market={s.market} close={null} /> <LiveDayChange ticker={s.ticker} className="text-xs" /></span>
            </div>
            {s.rs != null && (
              <dl className={cn("grid gap-x-2 gap-y-1.5 text-xs", shape ? "grid-cols-4" : "grid-cols-3")}>
                {columns.map((key) => (
                  <div key={key} className="flex flex-col gap-0.5"><dt className={cn("truncate text-[0.65rem] text-muted-foreground", key === sort.key && "font-semibold text-foreground")}>{measure(key).short}{place(key) && ` ${place(key)}`}</dt><dd className="tabular-nums"><Figure s={s} of={key} /></dd></div>
                ))}
                {shape && <div className="flex flex-col gap-0.5"><dt className="truncate text-[0.65rem] text-muted-foreground">{shape.title}</dt><dd>{shape.draw(s)}</dd></div>}
              </dl>
            )}
            {industry && s.industry && <p className="truncate text-xs text-muted-foreground"><IndustryLink market={s.market} name={s.industry} /></p>}
          </li>
        ))}
      </ul>
    </>
  )
}
