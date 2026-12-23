import type { Metadata } from "next"
import Link from "next/link"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"

import { IndustryLink } from "@/components/market/industry-link"
import { RsTrack } from "@/components/market/rs-track"
import { PageHeader } from "@/components/page-header"
import { ChartTabs } from "@/components/reports/chart-tabs"
import { OddsPanel } from "@/components/reports/odds-panel"
import { SpectrumLegend, Strip } from "@/components/reports/spectrum"
import { Section } from "@/components/section"
import { Signed } from "@/components/signed"
import { StockName } from "@/components/stock/stock-name"
import { clubLabel, reportsData, shareOf, statsData, stockOf } from "@/lib/data"
import { factorsOf, type Group } from "@/lib/factors"
import { date, num, pct } from "@/lib/format"
import { rateSpan } from "@/lib/intervals"
import type { Report } from "@/lib/schemas"
import { RESULTS, wallRows } from "@/lib/wall"

export const metadata: Metadata = {
  title: "2배 상승 종목 분석",
  description: "발간 후 24개월 안에 2배 이상 오른 리포트의 발간 시점 특징.",
}

const RECENT = 92 // days
const LISTED = 10

/** The newest buy report on each share from the last three months, the strongest share first. */
function recentByStrength() {
  const since = new Date(Date.parse(reportsData.as_of) - RECENT * 86_400_000).toISOString().slice(0, 10), seen = new Set<string>()
  return wallRows(reportsData.reports).reverse().flatMap((report) => {
    const stock = stockOf(report.ticker)
    if (report.date < since || seen.has(report.ticker) || !stock) return []
    seen.add(report.ticker)
    return [{ report, stock }]
  }).sort((a, b) => b.stock.rs - a.stock.rs).slice(0, LISTED)
}

/** How far today's price is from the target. The target's own won would be wrong after a split; its upside is not. */
const toTarget = (r: Report) => (r.upside_pct === null || r.return_pct === null ? null : ((1 + r.upside_pct / 100) / (1 + r.return_pct / 100) - 1) * 100)

export default function StatsPage() {
  const { universe, consensus } = statsData, base = universe.base_rate_pct
  const factors = factorsOf(statsData), apart = factors.filter((f) => f.apart), rest = factors.filter((f) => !f.apart), first = apart[0]
  const clubs: Group[] = consensus.groups.map((g) => ({ label: `학회 ${g.label}`, n: g.n, odds: rateSpan(Math.round((g.success_pct * g.n) / 100), g.n)! }))
  const panels = [...apart.slice(0, 3).map((f) => ({ title: f.label, groups: f.thirds })), { title: `${consensus.window_days}일 안에 다룬 학회`, groups: clubs }]
  const ends = panels.flatMap((p) => p.groups.flatMap((g) => g.odds.range ?? [g.odds.mid])), domain: [number, number] = [Math.floor(Math.min(...ends) / 10) * 10, Math.ceil(Math.max(...ends) / 10) * 10]
  const results = RESULTS.map((r) => universe.n_by_tier[r.key] ?? 0), recent = recentByStrength()

  return (
    <>
      <nav aria-label="경로" className="mb-3 text-xs text-muted-foreground">
        <Link href="/reports" className="tap-area underline-offset-4 hover:underline">리포트</Link> / 2배 상승 종목 분석
      </nav>
      <PageHeader
        title="2배 상승 종목 분석"
        description={`2019년 7월 이후 리포트 ${num(universe.n_reports)}건 중 ${pct(base, 0, false)}가 24개월 안에 2배 이상 올랐습니다.`}
        meta={`${date(reportsData.as_of)} 종가 기준. 학회별 종목당 첫 리포트만 셌습니다.`}
      />

      <figure className="flex flex-col gap-2.5">
        <figcaption className="text-xs font-semibold">24개월 최고 수익률</figcaption>
        <Strip results={results} className="h-7 rounded-md" />
        <SpectrumLegend label="24개월 최고 수익률 구간" results={results} />
      </figure>

      <Section
        title="발간 시점의 특징과 2배 상승 비율"
        description={first && `${first.label}이 ${first.thirds[2]!.label}인 종목은 ${pct(first.thirds[2]!.odds.mid, 0, false)}가 2배 올랐고, ${first.thirds[0]!.label}은 ${pct(first.thirds[0]!.odds.mid, 0, false)}였습니다. 과거 표본의 상관관계이며 예측이 아닙니다.`}
      >
        <ChartTabs
          title={<p className="text-[0.6875rem] text-muted-foreground"><span aria-hidden className="me-1.5 inline-block w-4 border-t border-dashed border-foreground/50 align-middle" />전체 {pct(base, 0, false)}, 세로선은 95% 신뢰구간</p>}
          caption="발간 시점의 값으로 나눈 세 구간의 2배 상승 비율" head={["요인", "낮은 ⅓", "중간 ⅓", "높은 ⅓"]}
          rows={factors.map((f) => [f.desc ? `${f.label} (${f.desc})` : f.label, ...f.thirds.map((g) => `${pct(g.odds.mid, 0, false)} (${g.label})`)])}
        >
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">{panels.map((p) => <OddsPanel key={p.title} {...p} base={base} domain={domain} />)}</div>
          <p className="mt-3 text-xs/relaxed break-keep text-muted-foreground">{rest.map((f) => f.label).join(", ")}은 낮은 쪽과 높은 쪽의 차이가 오차 범위 안입니다.</p>
        </ChartTabs>
      </Section>

      {recent.length > 0 && (
        <Section
          title="최근 3개월 리포트의 RS 순위" description="오르던 종목이 유리했던 만큼, 최근 매수 리포트를 현재 RS가 높은 순으로 보여 줍니다."
          action={<Link href="/ideas" className="tap-area text-xs underline underline-offset-4">매수 후보</Link>}
        >
          <div className="hidden rounded-xl border md:block">
            <Table>
              <TableCaption className="sr-only">최근 3개월 매수 리포트, 현재 RS가 높은 순</TableCaption>
              <TableHeader>
                <TableRow>
                  <TableHead scope="col">종목과 업종</TableHead><TableHead scope="col">학회</TableHead><TableHead scope="col">발간일</TableHead><TableHead scope="col">RS, 한 달 변화</TableHead>
                  <TableHead scope="col" className="text-right">발간 후</TableHead><TableHead scope="col" className="text-right">목표가까지</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {recent.map(({ report: r, stock }) => (
                  <TableRow key={r.id}>
                    <th scope="row" className="p-2 text-left font-medium"><StockName name={r.name} ticker={r.ticker} /><span className="block text-[0.7rem] font-normal text-muted-foreground"><IndustryLink market={stock.market} name={shareOf(r.ticker)?.industry ?? null} /></span></th>
                    <TableCell><Link href={`/clubs/${r.club}`} className="tap-area underline-offset-4 hover:underline">{clubLabel(r.club)}</Link></TableCell>
                    <TableCell>{date(r.date)}</TableCell>
                    <TableCell><span className="flex items-center gap-3"><b className="w-5 text-right font-semibold">{stock.rs}</b><RsTrack now={stock.rs} before={stock.rs_month_ago} /></span></TableCell>
                    <TableCell className="text-right"><Signed value={r.return_pct} /></TableCell>
                    <TableCell className="text-right">{r.target_hit ? <span className="text-muted-foreground">도달</span> : pct(toTarget(r), 0)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
          <ul className="flex flex-col divide-y rounded-xl border md:hidden" aria-label="최근 3개월 매수 리포트, 현재 RS가 높은 순">
            {recent.map(({ report: r, stock }) => (
              <li key={r.id} className="flex flex-col gap-1 p-3 text-sm">
                <p className="flex items-baseline justify-between gap-2"><span className="min-w-0 truncate font-medium"><StockName name={r.name} ticker={r.ticker} /></span><span className="font-semibold tabular-nums">RS {stock.rs}</span></p>
                <p className="flex flex-wrap gap-x-2.5 text-xs text-muted-foreground tabular-nums"><span>{date(r.date)}</span><span>{clubLabel(r.club)}</span><IndustryLink market={stock.market} name={shareOf(r.ticker)?.industry ?? null} /></p>
                <p className="flex gap-x-2.5 text-xs text-muted-foreground tabular-nums"><span>발간 후 <Signed value={r.return_pct} /></span><span>목표가 {r.target_hit ? "도달" : `까지 ${pct(toTarget(r), 0)}`}</span></p>
              </li>
            ))}
          </ul>
        </Section>
      )}
    </>
  )
}
