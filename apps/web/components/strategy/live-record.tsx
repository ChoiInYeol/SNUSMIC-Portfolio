import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"

import { TimeChart } from "@/components/charts/time-chart"
import { KpiList } from "@/components/kpi"
import { Signed } from "@/components/signed"
import { StockName } from "@/components/stock/stock-name"
import { placeOf } from "@/lib/data"
import { date, num } from "@/lib/format"
import type { Ideas } from "@/lib/schemas"

const STATUS = { waiting: "매수 대기", held: "보유", sold: "매도" } as const
const SHOWN = 20
const LINES = [
  { key: "rule", name: "전략", color: "--chart-1", width: 3 },
  { key: "basket", name: "조건 통과 종목 동일 비중", color: "--chart-3", width: 2 },
  { key: "switch", name: "종목 대신 코스피", color: "--chart-2", width: 2 },
  { key: "index", name: "코스피 계속 보유", color: "--chart-muted", width: 2 },
] as const
const ENOUGH = 5 // sessions: fewer make a stroke, not a line

/** The strategy as published, evening by evening, beside what it has to beat, and what each share it chose has made. */
export function LiveRecord({ track, record: r }: Pick<Ideas, "track" | "record">) {
  const picks = r.picks.slice(0, SHOWN).map((p) => ({ ...p, name: placeOf(p.market, p.ticker, p.name).name, id: `${p.market}-${p.ticker}-${p.listed}` }))
  return (
    <div className="flex flex-col gap-6">
      {track ? (
        <div className="flex flex-col gap-4">
          <KpiList items={LINES.map((line) => ({ label: line.name, value: <Signed value={track[line.key].at(-1)!} digits={2} /> }))} />
          {track.dates.length >= ENOUGH && (
            <TimeChart label="공개한 뒤 전략과 코스피의 누적 수익률" dates={track.dates} format="pct" series={LINES.map((line) => ({ key: line.key, label: line.name, color: line.color, width: line.width, values: track[line.key] }))} />
          )}
        </div>
      ) : <p className="rounded-xl border bg-card p-4 text-sm text-muted-foreground">공개한 뒤 지난 거래일이 아직 없습니다.</p>}
      {picks.length > 0 && (
        <section aria-labelledby="picks" className="flex min-w-0 flex-col gap-3">
          <div className="flex flex-col gap-0.5">
            <h3 id="picks" className="text-sm font-semibold">종목별 성과</h3>
            {r.scored > 0 && <p className="text-sm text-muted-foreground tabular-nums">{num(r.scored)}종목 평균 <Signed value={r.avg_return_pct} className="font-semibold" />, 코스피 <Signed value={r.avg_index_pct} />, 코스피 상회 {num(r.beat)}종목</p>}
          </div>
          <div className="hidden rounded-xl border md:block">
            <Table>
              <TableCaption className="sr-only">선정 종목의 모의 성과, 최근 순</TableCaption>
              <TableHeader>
                <TableRow>
                  <TableHead scope="col">종목</TableHead>
                  <TableHead scope="col">선정일</TableHead>
                  <TableHead scope="col">매수일</TableHead>
                  <TableHead scope="col">상태</TableHead>
                  <TableHead scope="col" className="text-right">수익률</TableHead>
                  <TableHead scope="col" className="text-right">코스피</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {picks.map((p) => (
                  <TableRow key={p.id}>
                    <th scope="row" className="max-w-56 truncate p-2 text-left font-medium"><StockName name={p.name} ticker={p.ticker} /></th>
                    <TableCell className="whitespace-nowrap">{date(p.listed)}</TableCell>
                    <TableCell className="whitespace-nowrap">{date(p.entry_date)}</TableCell>
                    <TableCell className="whitespace-nowrap text-muted-foreground">{STATUS[p.status]}</TableCell>
                    <TableCell className="text-right font-semibold"><Signed value={p.return_pct} /></TableCell>
                    <TableCell className="text-right"><Signed value={p.index_pct} /></TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
          <ul className="flex flex-col divide-y rounded-xl border bg-card md:hidden" aria-label="선정 종목의 모의 성과">
            {picks.map((p) => (
              <li key={p.id} className="flex items-center justify-between gap-3 px-4 py-2.5 text-sm">
                <span className="flex min-w-0 flex-col">
                  <span className="truncate font-medium"><StockName name={p.name} ticker={p.ticker} /></span>
                  <span className="text-xs text-muted-foreground tabular-nums">{p.entry_date ? `${date(p.entry_date).slice(5)} 매수${p.status === "sold" ? `, ${date(p.exit_date).slice(5)} 매도` : ""}` : STATUS[p.status]}</span>
                </span>
                {p.return_pct != null && <span className="flex shrink-0 flex-col items-end"><Signed value={p.return_pct} className="font-semibold" /><span className="text-xs text-muted-foreground">코스피 <Signed value={p.index_pct} /></span></span>}
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  )
}
