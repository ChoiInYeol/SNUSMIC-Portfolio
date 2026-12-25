import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"

import { TimeChart } from "@/components/charts/time-chart"
import { KpiList } from "@/components/kpi"
import { Signed } from "@/components/signed"
import { StockName } from "@/components/stock/stock-name"
import { placeOf } from "@/lib/data"
import { date, num } from "@/lib/format"
import type { Ideas } from "@/lib/schemas"
import { STRATEGY } from "@/lib/sizing"

const SHOWN = 20
const LINES = [
  { key: "rule", name: STRATEGY.name, color: "--chart-1", width: 3 },
  { key: "kospi", name: "코스피", color: "--foreground", width: 2 },
  { key: "sp500", name: "S&P 500", color: "--muted-foreground", width: 2 },
] as const
const ENOUGH = 5 // sessions: fewer make a stroke, not a line

/** The strategy as published, evening by evening, beside the two indexes, and what each share it chose has made. */
export function LiveRecord({ track, record: r }: Pick<Ideas, "track" | "record">) {
  const picks = r.picks.slice(0, SHOWN).map((p) => ({ ...p, name: placeOf(p.market, p.ticker, p.name).name, id: `${p.market}-${p.ticker}-${p.listed}` }))
  return (
    <div className="flex flex-col gap-8">
      {track ? (
        <div className="flex flex-col gap-4">
          <KpiList className="lg:grid-cols-3" items={LINES.map((line) => ({ label: line.name, value: <Signed value={track[line.key].at(-1)!} digits={2} /> }))} />
          {track.dates.length >= ENOUGH && (
            <TimeChart label="공개 후 전략과 지수의 누적 수익률" dates={track.dates} format="pct" series={LINES.map((line) => ({ key: line.key, label: line.name, color: line.color, width: line.width, values: track[line.key] }))} />
          )}
        </div>
      ) : <p className="rounded-xl border bg-card p-4 text-sm text-muted-foreground">공개한 뒤 아직 거래일이 지나지 않았습니다. 다음 거래일부터 매일 쌓입니다.</p>}
      {picks.length > 0 && (
        <section aria-labelledby="picks" className="flex min-w-0 flex-col gap-3">
          <div className="flex flex-col gap-0.5">
            <h3 id="picks" className="text-sm font-semibold">종목별 수익률</h3>
            <p className="text-xs/relaxed text-pretty text-muted-foreground tabular-nums">
              {r.scored > 0 && <>산 종목 {num(r.scored)}개의 평균 수익률은 <Signed value={r.avg_return_pct} className="font-semibold" />, 같은 기간 지수는 <Signed value={r.avg_index_pct} />입니다. {num(r.beat)}개가 지수보다 높았습니다. </>}
              지수는 국내 종목이면 코스피, 미국 종목이면 S&P 500입니다.{r.picks.length > SHOWN && ` 최근에 고른 ${SHOWN}개를 보여 줍니다.`}
            </p>
          </div>
          <div className="hidden rounded-xl border md:block">
            <Table>
              <TableCaption className="sr-only">전략이 고른 종목의 수익률, 최근에 고른 순서</TableCaption>
              <TableHeader>
                <TableRow>
                  <TableHead scope="col">종목</TableHead>
                  <TableHead scope="col">고른 날</TableHead>
                  <TableHead scope="col">산 날</TableHead>
                  <TableHead scope="col">판 날</TableHead>
                  <TableHead scope="col" className="text-right">수익률</TableHead>
                  <TableHead scope="col" className="text-right">같은 기간 지수</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {picks.map((p) => (
                  <TableRow key={p.id}>
                    <th scope="row" className="max-w-56 truncate p-2 text-left font-medium"><StockName name={p.name} ticker={p.ticker} /></th>
                    <TableCell>{date(p.listed)}</TableCell>
                    <TableCell>{p.entry_date ? date(p.entry_date) : <span className="text-muted-foreground">아직 사지 않음</span>}</TableCell>
                    <TableCell>{p.exit_date ? date(p.exit_date) : p.entry_date && <span className="text-muted-foreground">보유 중</span>}</TableCell>
                    <TableCell className="text-right font-semibold"><Signed value={p.return_pct} /></TableCell>
                    <TableCell className="text-right"><Signed value={p.index_pct} /></TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
          <ul className="flex flex-col divide-y rounded-xl border bg-card md:hidden" aria-label="전략이 고른 종목의 수익률">
            {picks.map((p) => (
              <li key={p.id} className="flex items-center justify-between gap-3 px-4 py-2.5 text-sm">
                <span className="flex min-w-0 flex-col">
                  <span className="truncate font-medium"><StockName name={p.name} ticker={p.ticker} /></span>
                  <span className="text-xs text-muted-foreground tabular-nums">{p.entry_date ? `${date(p.entry_date).slice(5)} 매수, ${p.exit_date ? `${date(p.exit_date).slice(5)} 매도` : "보유 중"}` : "아직 사지 않음"}</span>
                </span>
                {p.return_pct != null && <span className="flex shrink-0 flex-col items-end"><Signed value={p.return_pct} className="font-semibold" /><span className="text-xs text-muted-foreground">지수 <Signed value={p.index_pct} /></span></span>}
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  )
}
