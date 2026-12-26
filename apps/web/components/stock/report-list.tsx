import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import Link from "next/link"

import { Detail, Hit, ISSUE, Sources, STANCE, Target } from "@/components/report-cells"
import { Signed } from "@/components/signed"
import { CallLegend, callScale, CallTrack } from "@/components/stock/call-track"
import { clubLabel } from "@/lib/data"
import { date, pct, price } from "@/lib/format"
import type { SharePage } from "@/lib/share-page"

import { ReportCard, ReportRow, ShowOnChart } from "./report-mark"

type Row = SharePage["reports"][number]

/** What each club said and what the price did next, newest first. Its date shows the report on the chart, where there is one. */
export function ReportList({ name, reports, charted }: { name: string; reports: Row[]; charted: boolean }) {
  const at = callScale(reports)
  const when = (r: Row) => charted && r.date
    ? <ShowOnChart id={r.id} label={`${date(r.date)} ${clubLabel(r.club)} 리포트`}>{date(r.date)}</ShowOnChart>
    : date(r.date)
  const issue = (r: Row) => r.issue && <span className="text-xs text-muted-foreground">{ISSUE[r.issue] ?? r.issue}</span>
  return (
    <div className="flex flex-col gap-3">
      <CallLegend />
      <div className="hidden rounded-xl border md:block">
        <Table>
          <TableCaption className="sr-only">{name} 리포트의 목표가와 발간 후 수익률, 최근 순</TableCaption>
          <TableHeader>
            <TableRow>
              <TableHead scope="col">발간일</TableHead>
              <TableHead scope="col">학회</TableHead>
              <TableHead scope="col">의견</TableHead>
              <TableHead scope="col" className="w-1/3">발간 후 주가</TableHead>
              <TableHead scope="col" className="text-right">목표가<Detail>목표 수익률</Detail></TableHead>
              <TableHead scope="col" className="text-right">최고 수익률<Detail>발간 후 2년 안</Detail></TableHead>
              <TableHead scope="col" className="text-right">현재 수익률</TableHead>
              <TableHead scope="col">목표가 도달</TableHead>
              <TableHead scope="col">자료</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {reports.map((r) => (
              <ReportRow key={r.id} id={r.id}>
                <th scope="row" className="p-2 text-left font-medium whitespace-nowrap tabular-nums">{when(r)}</th>
                <TableCell><Link href={`/clubs/${r.club}`} className="tap-area underline-offset-4 hover:underline">{clubLabel(r.club)}</Link></TableCell>
                <TableCell>{STANCE[r.stance]}</TableCell>
                <TableCell>{issue(r) || <CallTrack call={r} at={at} />}</TableCell>
                <TableCell className="text-right tabular-nums"><Target r={r} /></TableCell>
                <TableCell className="text-right"><Signed value={r.peak_pct} /></TableCell>
                <TableCell className="text-right"><Signed value={r.return_pct} /></TableCell>
                <TableCell><Hit r={r} /></TableCell>
                <TableCell><Sources r={r} /></TableCell>
              </ReportRow>
            ))}
          </TableBody>
        </Table>
      </div>
      <ul className="flex flex-col divide-y overflow-hidden rounded-xl border md:hidden" aria-label={`${name} 리포트`}>
        {reports.map((r) => (
          <ReportCard key={r.id} id={r.id}>
            <div className="flex items-baseline justify-between gap-2">
              <span className="font-medium">{clubLabel(r.club)} <span className="ms-1 text-xs font-normal text-muted-foreground tabular-nums">{when(r)} {STANCE[r.stance]}</span></span>
              {issue(r) || <Signed value={r.return_pct} className="font-medium" />}
            </div>
            {!r.issue && <CallTrack call={r} at={at} />}
            <div className="flex flex-wrap gap-x-3 gap-y-1 text-xs text-muted-foreground">
              {r.target != null && <span className="tabular-nums">목표가 {price(r.target, r.market)} ({pct(r.upside_pct)})</span>}
              <span>2년 안 최고 <Signed value={r.peak_pct} /></span>
              <span><Hit r={r} /></span>
              <Sources r={r} />
            </div>
          </ReportCard>
        ))}
      </ul>
    </div>
  )
}
