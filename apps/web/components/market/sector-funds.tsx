"use client"

import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import { useRef, useState } from "react"

import { LiveDayChange, LivePrice, LiveStamps, useFreshQuotes } from "@/components/live/live"
import { ShowAll } from "@/components/market/show-all"
import { SortPick } from "@/components/market/sort-pick"
import { Section } from "@/components/section"
import { Signed } from "@/components/signed"
import { SortHead } from "@/components/sort-head"
import { StockName } from "@/components/stock/stock-name"
import { num } from "@/lib/format"
import { monthDay } from "@/lib/moments"
import { useOrder } from "@/lib/query"
import { dayText, MARKET_NAME } from "@/lib/rotation"
import type { Market, SectorFund, SectorFunds as Ranking } from "@/lib/schemas"
import { STRATEGY } from "@/lib/sizing"

const FIRST = 10
type Column = "rs" | "return_1m" | "return_3m" | "return_12m"
type Key = Column | "today"
const COLUMNS: { key: Column; label: string; detail?: string; order: string }[] = [
  { key: "rs", label: "RS", order: "RS 높은 순" },
  { key: "return_1m", label: "1개월", detail: "수익률", order: "1개월 수익률 높은 순" },
  { key: "return_3m", label: "3개월", detail: "수익률", order: "3개월 수익률 높은 순" },
  { key: "return_12m", label: "1년", detail: "수익률", order: "1년 수익률 높은 순" },
]
const ORDERS: { key: Key; order: string }[] = [...COLUMNS, { key: "today", order: "등락률 높은 순" }]

const Value = ({ fund, of }: { fund: SectorFund; of: Column }) => (of === "rs" ? <span className="font-semibold">{num(fund.rs)}</span> : <Signed value={fund[of]} />)

/** One ETF for each sector of the chosen market, the strongest first, with what it costs now. */
export function SectorFunds({ market, ranking: { as_of, funds } }: { market: Market; ranking: Ranking }) {
  const { key: sort, turned, press, pick } = useOrder("etf", ORDERS.map((o) => o.key), "rs")
  const [all, setAll] = useState(false)
  const list = useRef<HTMLDivElement>(null)
  const quotes = useFreshQuotes(funds.map((f) => f.ticker))
  const valueOf = (fund: SectorFund) => {
    if (sort === "rs") return -fund.rank
    if (sort !== "today") return fund[sort]
    const quote = quotes[fund.ticker] // comes with the live prices: until then, and without them, the funds stand by rank
    return quote?.previous ? quote.price / quote.previous : null
  }
  const rows = [...funds].sort((a, b) => {
    const x = valueOf(a), y = valueOf(b)
    if (x == null || y == null) return x === y ? a.rank - b.rank : x == null ? 1 : -1
    return (turned ? x - y : y - x) || a.rank - b.rank
  }).slice(0, all ? undefined : FIRST)
  const order = (key: Key) => ({ desc: sort === key ? !turned : null, onSort: () => press(key) })
  const shares = funds.map((f) => ({ market, ticker: f.ticker })), caption = `${MARKET_NAME[market]} 업종 ETF의 RS 순위, 수익률과 현재가`
  return (
    <Section
      id="funds" title="업종 ETF 순위" action={<LiveStamps shares={shares} asOf={monthDay(as_of)} />}
      description={`업종마다 규모가 큰 ETF를 하나씩 골라 ${dayText(as_of)} 종가로 RS 순위를 매겼습니다. 이미 오른 순서를 보여 줄 뿐이라, ${STRATEGY.name} 전략은 이 순위로 사고팔지 않습니다.`}
    >
      <div ref={list} className="flex flex-col items-start gap-3">
        <SortPick value={sort} items={ORDERS.map((o) => ({ value: o.key, label: o.order }))} onSort={pick} />
        <div className="hidden w-full rounded-xl border bg-card md:block">
          <Table>
            <TableCaption className="sr-only">{caption}</TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead scope="col" className="text-end">순위</TableHead>
                <TableHead scope="col" className="text-end">한 달 전 순위</TableHead>
                <TableHead scope="col" className="ps-6">업종</TableHead>
                <TableHead scope="col">ETF</TableHead>
                {COLUMNS.map((c) => <SortHead key={c.key} label={c.label} detail={c.detail} {...order(c.key)} />)}
                <TableHead scope="col" className="text-end">현재가</TableHead>
                <SortHead label="등락률" {...order("today")} />
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((f) => (
                <TableRow key={f.ticker}>
                  <TableCell className="text-end font-semibold">{f.rank}</TableCell>
                  <TableCell className="text-end text-muted-foreground">{f.rank_month_ago ?? "–"}</TableCell>
                  <th scope="row" className="p-2 ps-6 text-start font-medium">{f.sector}</th>
                  <TableCell><StockName name={f.name} ticker={f.ticker} /></TableCell>
                  {COLUMNS.map((c) => <TableCell key={c.key} className="text-end"><Value fund={f} of={c.key} /></TableCell>)}
                  <TableCell className="text-end"><LivePrice ticker={f.ticker} market={market} close={f.close} /></TableCell>
                  <TableCell className="text-end"><LiveDayChange ticker={f.ticker} /></TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
        <ol className="flex w-full flex-col divide-y rounded-xl border bg-card md:hidden" aria-label={caption}>
          {rows.map((f) => (
            <li key={f.ticker} className="flex flex-col gap-2 p-3">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="text-sm font-medium"><span className="me-1.5 text-muted-foreground tabular-nums">{f.rank}위</span>{f.sector}</p>
                  <p className="text-xs"><StockName name={f.name} ticker={f.ticker} /></p>
                </div>
                <p className="flex shrink-0 flex-col items-end text-xs"><LivePrice ticker={f.ticker} market={market} close={f.close} className="text-sm font-medium" /><LiveDayChange ticker={f.ticker} /></p>
              </div>
              <dl className="grid grid-cols-5 gap-x-2 text-xs">
                {COLUMNS.map((c) => <div key={c.key} className="flex flex-col gap-0.5"><dt className="text-[0.65rem] text-muted-foreground">{c.label}</dt><dd className="tabular-nums"><Value fund={f} of={c.key} /></dd></div>)}
                <div className="flex flex-col gap-0.5"><dt className="text-[0.65rem] text-muted-foreground">한 달 전</dt><dd className="tabular-nums">{f.rank_month_ago ? `${f.rank_month_ago}위` : "–"}</dd></div>
              </dl>
            </li>
          ))}
        </ol>
        {funds.length > FIRST && <ShowAll list={list} first={FIRST} label={`ETF ${funds.length}개 모두 보기`} all={all} onAll={setAll} />}
      </div>
    </Section>
  )
}
