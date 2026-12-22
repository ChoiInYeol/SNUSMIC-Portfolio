import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"

import { Signed } from "@/components/signed"
import { StockName } from "@/components/stock/stock-name"
import { reportedTickers } from "@/lib/data"
import { date, num } from "@/lib/format"
import type { IdeaRecord } from "@/lib/schemas"

const STATUS = { waiting: "매수 대기", held: "보유", sold: "매도" } as const
const SHOWN = 20

/** What each recommended list has really returned since it was first published, wins and losses alike. */
export function TrackRecord({ lists }: { lists: { key: string; label: string; record: IdeaRecord }[] }) {
  const scored = lists.filter((l) => l.record.scored > 0)
  if (scored.length === 0) return <p className="rounded-xl border p-4 text-sm text-muted-foreground">{date(lists.map((l) => l.record.since).filter((d) => d != null).sort()[0] ?? null)}부터 집계합니다. 아직 매수한 종목이 없습니다.</p>
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      {scored.map(({ key, label, record: r }) => (
        <section key={key} aria-labelledby={`record-${key}`} className="flex min-w-0 flex-col gap-3">
          <h3 id={`record-${key}`} className="text-sm font-medium">{label}</h3>
          <p className="text-sm text-muted-foreground tabular-nums">
            {date(r.since)} 이후 {num(r.scored)}종목 평균 <Signed value={r.avg_return_pct} className="font-semibold" />, 지수 <Signed value={r.avg_index_pct} />, 지수 상회 {num(r.beat)}종목
          </p>
          {r.picks.length > 0 && (
            <div className="rounded-xl border">
              <Table>
                <TableCaption className="sr-only">{label} 선정 종목의 모의 성과, 최근 순</TableCaption>
                <TableHeader>
                  <TableRow>
                    <TableHead scope="col">종목</TableHead>
                    <TableHead scope="col">매수일</TableHead>
                    <TableHead scope="col">상태</TableHead>
                    <TableHead scope="col" className="text-right">수익률</TableHead>
                    <TableHead scope="col" className="text-right">지수</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {r.picks.slice(0, SHOWN).map((p) => (
                    <TableRow key={`${p.market}-${p.ticker}-${p.listed}`}>
                      <th scope="row" className="max-w-40 truncate p-2 text-left font-medium"><StockName name={p.name} ticker={p.ticker} linked={reportedTickers.has(p.ticker)} /></th>
                      <TableCell className="whitespace-nowrap tabular-nums">{date(p.entry_date)}</TableCell>
                      <TableCell className="whitespace-nowrap text-muted-foreground">{STATUS[p.status]}</TableCell>
                      <TableCell className="text-right"><Signed value={p.return_pct} /></TableCell>
                      <TableCell className="text-right"><Signed value={p.index_pct} /></TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}
        </section>
      ))}
    </div>
  )
}
