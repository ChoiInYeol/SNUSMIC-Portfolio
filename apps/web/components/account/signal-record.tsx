import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"

import { KpiList } from "@/components/kpi"
import { Signed } from "@/components/signed"
import { StockName } from "@/components/stock/stock-name"
import { clubLabel } from "@/lib/data"
import { date, num, pct, price } from "@/lib/format"
import { placeOf } from "@/lib/holdings"
import type { StrategyPage } from "@/lib/schemas"

const STATUS = { tracking: "보유", pending: "매수 대기", unavailable: "시세 없음" } as const
const RECENT = 10

/** Every buy signal made public, bought at the next open and never sold: how the calls did, without the exits. */
export function SignalRecord({ forward: { summary: s, entries } }: { forward: StrategyPage["forward"] }) {
  const recent = entries.slice(0, RECENT).map((e) => ({ ...e, name: placeOf(e.market, e.ticker, e.name).name, clubs: e.trigger_schools.map(clubLabel).join(", ") }))
  return (
    <div className="flex flex-col gap-4">
      <KpiList className="lg:grid-cols-3" items={[
        { label: "매수 신호", value: `${num(s.n_signals)}건`, detail: `매수 대기 ${num(s.n_pending)}건${s.n_unavailable ? `, 시세 없음 ${num(s.n_unavailable)}건` : ""}` },
        { label: "평균 수익률", value: <Signed value={s.avg_return_pct} />, detail: `최고 ${pct(s.best_pct)}, 최저 ${pct(s.worst_pct)}` },
        { label: "승률", value: pct(s.win_rate_pct, 1, false), detail: `매수한 ${num(s.n_tracking)}건 기준` },
      ]} />
      <div className="hidden rounded-xl border md:block">
        <Table>
          <TableCaption className="sr-only">최근 매수 신호와 이후 수익률</TableCaption>
          <TableHeader>
            <TableRow>
              <TableHead scope="col">종목</TableHead>
              <TableHead scope="col">신호일</TableHead>
              <TableHead scope="col">학회</TableHead>
              <TableHead scope="col">상태</TableHead>
              <TableHead scope="col" className="text-right">매수가</TableHead>
              <TableHead scope="col" className="text-right">수익률</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {recent.map((e) => (
              <TableRow key={`${e.signal_date}-${e.market}-${e.ticker}`}>
                <th scope="row" className="max-w-56 truncate p-2 text-left font-medium"><StockName name={e.name} ticker={e.ticker} /></th>
                <TableCell className="whitespace-nowrap">{date(e.signal_date)}</TableCell>
                <TableCell className="whitespace-nowrap text-muted-foreground">{e.clubs}</TableCell>
                <TableCell className="whitespace-nowrap text-muted-foreground">{STATUS[e.status]}</TableCell>
                <TableCell className="text-right whitespace-nowrap">{price(e.entry_price, e.market)}</TableCell>
                <TableCell className="text-right font-semibold"><Signed value={e.return_pct} /></TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      <ul className="flex flex-col divide-y rounded-xl border bg-card md:hidden" aria-label="최근 매수 신호와 이후 수익률">
        {recent.map((e) => (
          <li key={`${e.signal_date}-${e.market}-${e.ticker}`} className="flex items-center justify-between gap-3 px-4 py-2.5 text-sm">
            <span className="flex min-w-0 flex-col">
              <span className="truncate font-medium"><StockName name={e.name} ticker={e.ticker} /></span>
              <span className="truncate text-xs text-muted-foreground tabular-nums">{date(e.signal_date).slice(5)} {e.clubs}</span>
            </span>
            {e.status === "tracking" ? <Signed value={e.return_pct} className="shrink-0 font-semibold" /> : <span className="shrink-0 text-xs text-muted-foreground">{STATUS[e.status]}</span>}
          </li>
        ))}
      </ul>
    </div>
  )
}
