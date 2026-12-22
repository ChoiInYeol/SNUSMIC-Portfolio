import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"

import { Signed } from "@/components/signed"
import { StockName } from "@/components/stock/stock-name"
import { reportedTickers } from "@/lib/data"
import { date, num } from "@/lib/format"
import type { Ideas } from "@/lib/schemas"

type Record = NonNullable<Ideas["lists"][number]["record"]>
const STATUS = { waiting: "살 날 기다림", held: "보유", sold: "팔았음" } as const
const SHOWN = 20

/** What each recommended list has really returned since it was first published, wins and losses alike. */
export function TrackRecord({ lists }: { lists: { key: string; label: string; record: Record }[] }) {
  return (
    <div className="grid gap-6 lg:grid-cols-2">
      {lists.map(({ key, label, record: r }) => (
        <section key={key} aria-labelledby={`record-${key}`} className="flex min-w-0 flex-col gap-3">
          <h3 id={`record-${key}`} className="text-sm font-medium">{label}</h3>
          <p className="text-sm text-muted-foreground tabular-nums">
            {r.scored === 0
              ? `${date(r.since)} 추천부터 기록합니다. 다음 장이 열리면 채점을 시작합니다.`
              : <>{date(r.since)}부터 {num(r.scored)}종목 평균 <Signed value={r.avg_return_pct} className="font-semibold" />, 같은 기간 지수 <Signed value={r.avg_index_pct} />. 지수보다 나은 종목은 {num(r.beat)}개입니다.</>}
          </p>
          {r.picks.length > 0 && (
            <div className="rounded-xl border">
              <Table>
                <TableCaption className="sr-only">{label} 추천의 실제 성적, 최근 순</TableCaption>
                <TableHeader>
                  <TableRow>
                    <TableHead scope="col">종목</TableHead>
                    <TableHead scope="col">산 날</TableHead>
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
