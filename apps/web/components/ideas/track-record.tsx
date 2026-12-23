import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"

import { Signed } from "@/components/signed"
import { StockName } from "@/components/stock/stock-name"
import { date, num } from "@/lib/format"
import { placeOf } from "@/lib/holdings"
import type { IdeaRecord } from "@/lib/schemas"

const STATUS = { waiting: "매수 대기", held: "보유", sold: "매도" } as const
const SHOWN = 20

/** What each recommended list has really returned since it was first published, wins and losses alike. */
export function TrackRecord({ lists }: { lists: { key: string; label: string; record: IdeaRecord }[] }) {
  const scored = lists.filter((l) => l.record.scored > 0)
  if (scored.length === 0) return <p className="rounded-xl border bg-card p-4 text-sm text-muted-foreground">{date(lists.map((l) => l.record.since).filter((d) => d != null).sort()[0] ?? null)}부터 집계합니다. 아직 매수한 종목이 없습니다.</p>
  return (
    <div className="flex flex-col gap-8">
      {scored.map(({ key, label, record: r }) => {
        const picks = r.picks.slice(0, SHOWN).map((p) => ({ ...p, name: placeOf(p.market, p.ticker, p.name).name, id: `${p.market}-${p.ticker}-${p.listed}` }))
        return (
          <section key={key} aria-labelledby={`record-${key}`} className="flex min-w-0 flex-col gap-3">
            <div className="flex flex-col gap-0.5">
              <h3 id={`record-${key}`} className="text-sm font-semibold">{label}</h3>
              <p className="text-sm break-keep text-muted-foreground tabular-nums">
                {date(r.since)} 이후 {num(r.scored)}종목 평균 <Signed value={r.avg_return_pct} className="font-semibold" />, 지수 <Signed value={r.avg_index_pct} />, 지수 상회 {num(r.beat)}종목
              </p>
            </div>
            <div className="hidden rounded-xl border md:block">
              <Table>
                <TableCaption className="sr-only">{label} 선정 종목의 모의 성과, 최근 순</TableCaption>
                <TableHeader>
                  <TableRow>
                    <TableHead scope="col">종목</TableHead>
                    <TableHead scope="col">선정일</TableHead>
                    <TableHead scope="col">매수일</TableHead>
                    <TableHead scope="col">상태</TableHead>
                    <TableHead scope="col" className="text-right">수익률</TableHead>
                    <TableHead scope="col" className="text-right">지수</TableHead>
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
            <ul className="flex flex-col divide-y rounded-xl border bg-card md:hidden" aria-label={`${label} 선정 종목의 모의 성과`}>
              {picks.map((p) => (
                <li key={p.id} className="flex items-center justify-between gap-3 px-4 py-2.5 text-sm">
                  <span className="flex min-w-0 flex-col">
                    <span className="truncate font-medium"><StockName name={p.name} ticker={p.ticker} /></span>
                    <span className="text-xs text-muted-foreground tabular-nums">{p.entry_date ? `${date(p.entry_date).slice(5)} 매수${p.status === "sold" ? `, ${date(p.exit_date).slice(5)} 매도` : ""}` : STATUS[p.status]}</span>
                  </span>
                  {p.return_pct != null && <span className="flex shrink-0 flex-col items-end"><Signed value={p.return_pct} className="font-semibold" /><span className="text-xs text-muted-foreground">지수 <Signed value={p.index_pct} /></span></span>}
                </li>
              ))}
            </ul>
          </section>
        )
      })}
    </div>
  )
}
