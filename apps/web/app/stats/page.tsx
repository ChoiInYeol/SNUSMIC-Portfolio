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
import { SectionNav } from "@/components/section-nav"
import { Signed } from "@/components/signed"
import { StockName } from "@/components/stock/stock-name"
import { clubLabel, reportsData, shareOf, statsData, stockOf } from "@/lib/data"
import { factorsOf, type Group } from "@/lib/factors"
import { date, num, pct } from "@/lib/format"
import { rateSpan } from "@/lib/intervals"
import { josa } from "@/lib/josa"
import { RS_TEXT } from "@/lib/rotation"
import type { Report } from "@/lib/schemas"
import { RESULTS, wallRows } from "@/lib/wall"

export const metadata: Metadata = {
  title: "2배 상승 종목",
  description: "학회 리포트가 나온 뒤 2년 안에 2배 이상 오른 종목의 비율과 특징.",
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
  const clubs: Group[] = consensus.groups.map((g) => ({ label: g.label, n: g.n, odds: rateSpan(Math.round((g.success_pct * g.n) / 100), g.n)! }))
  const panels = [...apart.slice(0, 3).map((f) => ({ title: f.label, groups: f.thirds })), { title: `${consensus.window_days}일 안에 같은 종목을 다룬 학회`, groups: clubs }]
  const ends = panels.flatMap((p) => p.groups.flatMap((g) => g.odds.range ?? [g.odds.mid])), domain: [number, number] = [Math.floor(Math.min(...ends) / 10) * 10, Math.ceil(Math.max(...ends) / 10) * 10]
  const results = RESULTS.map((r) => universe.n_by_tier[r.key] ?? 0), recent = recentByStrength()

  return (
    <>
      <SectionNav current="/stats" />
      <PageHeader
        title="2배 상승 종목"
        description={`2019년 7월 이후 나온 리포트 ${num(universe.n_reports)}건 중 ${pct(base, 0, false)}는 발간 후 2년 안에 주가가 2배 이상 오른 적이 있습니다.`}
        meta={`${date(reportsData.as_of)} 종가 기준. 한 학회가 같은 종목을 여러 번 다뤘으면 첫 리포트만 셌습니다.`}
      />

      <figure className="flex flex-col gap-2.5">
        <figcaption className="text-xs font-semibold">발간 후 2년 안 최고 수익률</figcaption>
        <Strip results={results} className="h-7 rounded-md" />
        <SpectrumLegend label="최고 수익률별 리포트 수" results={results} />
      </figure>

      <Section
        title="2배 오른 종목의 특징"
        description={first && `${josa(first.label, "이/가")} ${first.thirds[2]!.label}인 종목은 ${pct(first.thirds[2]!.odds.mid, 0, false)}가 2배 이상 올랐고, ${first.thirds[0]!.label}인 종목은 ${pct(first.thirds[0]!.odds.mid, 0, false)}였습니다. 과거에 그랬다는 뜻이며 앞으로도 그렇다는 보장은 없습니다.`}
      >
        <ChartTabs
          title={<p className="text-[0.6875rem]/relaxed text-muted-foreground">숫자는 2배 이상 오른 비율, 점선은 전체 평균 {pct(base, 0, false)}입니다. 세로선이 길수록 리포트가 적어 덜 확실합니다.</p>}
          caption="발간 당시의 특징에 따라 2배 이상 오른 비율" head={["특징", "낮은 종목", "중간 종목", "높은 종목"]}
          rows={factors.map((f) => [f.desc ? `${f.label} (${f.desc})` : f.label, ...f.thirds.map((g) => `${pct(g.odds.mid, 0, false)} (${g.label})`)])}
        >
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">{panels.map((p) => <OddsPanel key={p.title} {...p} base={base} domain={domain} />)}</div>
          <p className="mt-3 text-xs/relaxed text-muted-foreground">2배 오른 비율에 뚜렷한 차이가 없었던 특징: {rest.map((f) => f.label).join(", ")}</p>
        </ChartTabs>
      </Section>

      {recent.length > 0 && (
        <Section
          title="최근 리포트 중 지금 강한 종목" description={`최근 3개월 안에 나온 매수 리포트를 RS가 높은 순으로 보여 줍니다. ${RS_TEXT}`}
        >
          <div className="hidden rounded-xl border md:block">
            <Table>
              <TableCaption className="sr-only">최근 3개월 매수 리포트, RS가 높은 순</TableCaption>
              <TableHeader>
                <TableRow>
                  <TableHead scope="col">종목</TableHead><TableHead scope="col">학회</TableHead><TableHead scope="col">발간일</TableHead><TableHead scope="col">RS (빈 점은 한 달 전)</TableHead>
                  <TableHead scope="col" className="text-right">발간 후 수익률</TableHead><TableHead scope="col" className="text-right">목표가까지 남은 폭</TableHead>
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
          <ul className="flex flex-col divide-y rounded-xl border md:hidden" aria-label="최근 3개월 매수 리포트, RS가 높은 순">
            {recent.map(({ report: r, stock }) => (
              <li key={r.id} className="flex flex-col gap-1 p-3 text-sm">
                <p className="flex items-baseline justify-between gap-2"><span className="min-w-0 truncate font-medium"><StockName name={r.name} ticker={r.ticker} /></span><span className="font-semibold tabular-nums">RS {stock.rs}</span></p>
                <p className="flex flex-wrap gap-x-2.5 text-xs text-muted-foreground tabular-nums"><span>{date(r.date)}</span><span>{clubLabel(r.club)}</span><IndustryLink market={stock.market} name={shareOf(r.ticker)?.industry ?? null} /></p>
                <p className="flex gap-x-2.5 text-xs text-muted-foreground tabular-nums"><span>발간 후 수익률 <Signed value={r.return_pct} /></span><span>목표가{r.target_hit ? " 도달" : `까지 ${pct(toTarget(r), 0)}`}</span></p>
              </li>
            ))}
          </ul>
        </Section>
      )}
    </>
  )
}
