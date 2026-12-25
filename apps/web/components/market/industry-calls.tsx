import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import Link from "next/link"

import { KpiList } from "@/components/kpi"
import { Detail, Hit, ISSUE, STANCE, Target } from "@/components/report-cells"
import { Section } from "@/components/section"
import { Signed } from "@/components/signed"
import { StockName } from "@/components/stock/stock-name"
import { clubLabel } from "@/lib/data"
import { date, num, pct, price } from "@/lib/format"
import type { Tally } from "@/lib/industry"
import type { Report, Score } from "@/lib/schemas"

const LATEST = 8

/** A difference of two returns, so it may well pass -100. */
const Excess = ({ value }: { value: number | null }) => <Signed value={value} points className="whitespace-nowrap" />

/** Were the clubs any good here: their score on these shares beside their score on all, and what came of the latest calls. */
export function IndustryCalls({ name, score: s, all, reports }: { name: string; score: Tally; all: Score; reports: Report[] }) {
  const latest = reports.slice(0, LATEST)
  return (
    <Section id="calls" title="학회 리포트" description={s.reports ? `2019년 7월 이후 이 업종에 나온 매수 리포트 ${num(s.reports)}건의 성적을 전체 업종과 비교합니다. 수익률은 발간일 종가에 샀을 때 기준입니다.` : "2019년 7월 이후에 나온 매수 리포트가 없습니다."}>
      <div className="flex flex-col gap-4">
        {s.reports > 0 && (
          <KpiList
            items={[
              { label: "목표가 도달률", value: pct(s.hit_pct, 0, false), detail: s.targets ? <><span className="whitespace-nowrap">{num(s.targets)}건 중 {num(s.hits)}건,</span> <span className="whitespace-nowrap">전체 업종 {pct(all.hit_rate_pct, 0, false)}</span></> : "목표가가 있는 리포트 없음" },
              { label: "현재 수익률 (가운데 값)", value: <Signed value={s.median_return} />, detail: <>전체 업종 <Signed value={all.median_return_pct} /></> },
              { label: "지수와의 차이 (가운데 값)", value: <Excess value={s.median_alpha} />, detail: <>전체 업종 <Excess value={all.median_alpha_pct} /></> },
              { label: "발간일보다 오른 리포트", value: pct(s.win_pct, 0, false), detail: `전체 업종 ${pct(all.win_rate_pct, 0, false)}` },
            ]}
          />
        )}
        <div className="hidden rounded-xl border md:block">
          <Table>
            <TableCaption className="sr-only">{name} 업종의 최근 리포트 {latest.length}건</TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead scope="col">종목</TableHead><TableHead scope="col">발간일</TableHead><TableHead scope="col">학회</TableHead><TableHead scope="col">의견</TableHead>
                <TableHead scope="col" className="text-end">목표가<Detail>목표 수익률</Detail></TableHead><TableHead scope="col" className="text-end">최고 수익률<Detail>발간 후 2년 안</Detail></TableHead><TableHead scope="col" className="text-end">현재 수익률</TableHead><TableHead scope="col" className="ps-6">목표가 도달</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {latest.map((r) => (
                <TableRow key={r.id}>
                  <th scope="row" className="p-2 text-start font-medium"><StockName name={r.name} ticker={r.ticker} /></th>
                  <TableCell className="tabular-nums">{date(r.date)}</TableCell>
                  <TableCell><Link href={`/clubs/${r.club}`} className="tap-area underline-offset-4 hover:underline">{clubLabel(r.club)}</Link></TableCell>
                  <TableCell>{STANCE[r.stance]}</TableCell>
                  <TableCell className="text-end tabular-nums"><Target r={r} /></TableCell>
                  <TableCell className="text-end"><Signed value={r.peak_pct} /></TableCell>
                  <TableCell className="text-end">{r.issue ? <span className="text-muted-foreground">{ISSUE[r.issue] ?? r.issue}</span> : <Signed value={r.return_pct} className="font-medium" />}</TableCell>
                  <TableCell className="ps-6"><Hit r={r} /></TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
        <ul className="flex flex-col divide-y rounded-xl border md:hidden" aria-label={`${name} 업종의 최근 리포트`}>
          {latest.map((r) => (
            <li key={r.id} className="flex flex-col gap-1 p-3 text-sm">
              <div className="flex items-baseline justify-between gap-2">
                <span className="min-w-0 font-medium"><StockName name={r.name} ticker={r.ticker} /></span>
                {r.issue ? <span className="text-xs text-muted-foreground">{ISSUE[r.issue] ?? r.issue}</span> : <Signed value={r.return_pct} className="font-medium" />}
              </div>
              <p className="text-xs text-muted-foreground tabular-nums">{clubLabel(r.club)} {date(r.date)} {STANCE[r.stance]}</p>
              <p className="flex flex-wrap gap-x-3 text-xs text-muted-foreground tabular-nums">
                {r.target != null && <span>목표가 {price(r.target, r.market)} ({pct(r.upside_pct)})</span>}<span>2년 안 최고 <Signed value={r.peak_pct} /></span><Hit r={r} />
              </p>
            </li>
          ))}
        </ul>
        {reports.length > LATEST && <p className="text-xs text-muted-foreground tabular-nums">전체 {num(reports.length)}건 중 최근 {LATEST}건</p>}
      </div>
    </Section>
  )
}
