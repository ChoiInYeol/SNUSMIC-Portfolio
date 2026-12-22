import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import type { Metadata } from "next"
import Link from "next/link"
import { notFound } from "next/navigation"

import { KpiList } from "@/components/kpi"
import { RsTrack } from "@/components/market/rs-track"
import { StageMark, STAGE_TEXT } from "@/components/market/stage"
import { PageHeader } from "@/components/page-header"
import { Hit, ISSUE, Sources, STANCE, Target } from "@/components/report-cells"
import { Section } from "@/components/section"
import { Signed } from "@/components/signed"
import { CallLegend, callScale, CallTrack } from "@/components/stock/call-track"
import { StockName } from "@/components/stock/stock-name"
import { bookStrategy, clubLabel, marketData, reportedTickers, reportsData, stocksData } from "@/lib/data"
import { date, num, pct, price } from "@/lib/format"
import { compareReports, DEFAULT_SORT } from "@/lib/report-rows"

// Rendered on the first visit after a deploy and kept: 800 pages built ahead are 130 MB to upload every day.
export const dynamic = "force-static"

export function generateStaticParams() {
  return []
}

const PERIODS = [
  { label: "12개월", rs: "rs_12m", change: "return_12m" },
  { label: "6개월", rs: "rs_6m", change: null },
  { label: "3개월", rs: "rs_3m", change: "return_3m" },
  { label: "1개월", rs: "rs_1m", change: "return_1m" },
] as const

function load(ticker: string) {
  const reports = reportsData.reports.filter((r) => r.ticker === ticker).sort((a, b) => compareReports(a, b, DEFAULT_SORT))
  const latest = reports[0]
  if (!latest) return null
  const targeted = reports.filter((r) => r.target_hit != null)
  const stock = stocksData.stocks.find((s) => s.ticker === ticker)
  return {
    reports, latest, stock, name: latest.name, market: latest.market,
    clubs: [...new Set(reports.map((r) => r.club))],
    targeted: targeted.length, hits: targeted.filter((r) => r.target_hit).length,
    industry: marketData.industries.find((i) => i.market === stock?.market && i.name === stock?.industry),
    held: marketData.book.positions.find((p) => p.ticker === ticker),
  }
}

export async function generateMetadata({ params }: PageProps<"/stocks/[ticker]">): Promise<Metadata> {
  const s = load((await params).ticker)
  if (!s) return { title: "종목" }
  return { title: s.name, description: `${s.name} 학회 리포트 ${s.reports.length}건의 목표가와 실제 주가, 지금의 상대강도.` }
}

export default async function StockPage({ params }: PageProps<"/stocks/[ticker]">) {
  const { ticker } = await params
  const s = load(ticker)
  if (!s) notFound()
  const { reports, latest, stock, industry, held } = s
  const at = callScale(reports)
  const peers = industry?.leaders.filter((p) => p.ticker !== ticker) ?? []

  return (
    <>
      <nav aria-label="경로" className="mb-3 text-xs text-muted-foreground">
        <Link href="/#reports" className="tap-area underline-offset-4 hover:underline">리포트</Link> / {s.name}
      </nav>
      <PageHeader
        title={s.name}
        description={`학회 ${s.clubs.length}곳이 리포트 ${num(reports.length)}건을 냈습니다: ${s.clubs.map(clubLabel).join(", ")}.`}
        meta={`${s.market === "US" ? "미국" : "국내"} ${ticker}${stock?.industry ? `, ${stock.industry}` : ""}. 주가 기준일 ${date(reportsData.as_of)}`}
      />

      <KpiList
        items={[
          { label: "학회 리포트", value: `${num(reports.length)}건`, detail: `학회 ${s.clubs.length}곳, 최근 ${date(latest.date)}` },
          { label: "목표가 도달", value: s.targeted ? `${s.hits} / ${s.targeted}` : "–", detail: s.targeted ? "목표가를 채점한 리포트 중" : "채점할 목표가 없음" },
          { label: "상대강도 (RS)", value: stock ? stock.rs : "–", detail: stock ? `한 달 전 ${stock.rs_month_ago ?? "–"}. 99가 가장 강함` : "시가총액 상위 종목이 아니라 매기지 않음" },
          { label: "모델 포트폴리오", value: held ? pct(held.weight_pct, 1, false) : "없음", detail: held ? <>보유 중, 수익률 <Signed value={held.return_pct} /></> : `${bookStrategy.name} 기준` },
        ]}
      />

      <Section id="calls" title="부른 값과 간 값" description="리포트마다 발간일 주가를 0으로 놓고, 목표가와 그 뒤 24개월 안의 최고가, 지금 주가를 같은 눈금에 그렸습니다. 매수 의견은 막대가 세로줄을 넘으면 목표가에 닿은 것이고, 매도 의견은 주가가 그만큼 내려가야 도달입니다. 24개월이 지나 닿은 경우는 막대가 못 미쳐도 도달로 적습니다.">
        <div className="flex flex-col gap-3">
          <CallLegend />
          <div className="hidden rounded-xl border md:block">
            <Table>
              <TableCaption className="sr-only">{s.name} 리포트별 목표가와 이후 주가, 최근 순</TableCaption>
              <TableHeader>
                <TableRow>
                  <TableHead scope="col">발간일</TableHead>
                  <TableHead scope="col">학회</TableHead>
                  <TableHead scope="col">의견</TableHead>
                  <TableHead scope="col" className="w-1/3">발간 뒤 움직임</TableHead>
                  <TableHead scope="col" className="text-right">목표가</TableHead>
                  <TableHead scope="col" className="text-right">24개월 최고</TableHead>
                  <TableHead scope="col" className="text-right">지금</TableHead>
                  <TableHead scope="col">결과</TableHead>
                  <TableHead scope="col">자료</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {reports.map((r) => (
                  <TableRow key={r.id}>
                    <th scope="row" className="p-2 text-left font-medium whitespace-nowrap tabular-nums">{date(r.date)}</th>
                    <TableCell className="whitespace-nowrap"><Link href={`/clubs/${r.club}`} className="tap-area underline-offset-4 hover:underline">{clubLabel(r.club)}</Link></TableCell>
                    <TableCell>{STANCE[r.stance]}</TableCell>
                    <TableCell>{r.issue ? <span className="text-muted-foreground">{ISSUE[r.issue] ?? r.issue}</span> : <CallTrack call={r} at={at} />}</TableCell>
                    <TableCell className="text-right tabular-nums"><Target r={r} /></TableCell>
                    <TableCell className="text-right"><Signed value={r.peak_pct} /></TableCell>
                    <TableCell className="text-right"><Signed value={r.return_pct} /></TableCell>
                    <TableCell className="whitespace-nowrap"><Hit r={r} /></TableCell>
                    <TableCell className="whitespace-nowrap"><Sources r={r} /></TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
          <ul className="flex flex-col divide-y rounded-xl border md:hidden" aria-label={`${s.name} 리포트`}>
            {reports.map((r) => (
              <li key={r.id} className="flex flex-col gap-2 p-3 text-sm">
                <div className="flex items-baseline justify-between gap-2">
                  <span className="font-medium">{clubLabel(r.club)} <span className="text-xs font-normal text-muted-foreground tabular-nums">{date(r.date)} {STANCE[r.stance]}</span></span>
                  {r.issue ? <span className="text-xs text-muted-foreground">{ISSUE[r.issue] ?? r.issue}</span> : <Signed value={r.return_pct} className="font-medium" />}
                </div>
                {!r.issue && <CallTrack call={r} at={at} />}
                <div className="flex flex-wrap gap-x-3 gap-y-1 text-xs text-muted-foreground">
                  {r.target != null && <span className="tabular-nums">목표 {price(r.target, r.market)} ({pct(r.upside_pct)})</span>}
                  <span>최고 <Signed value={r.peak_pct} /></span>
                  <span><Hit r={r} /></span>
                </div>
                <div className="text-xs"><Sources r={r} /></div>
              </li>
            ))}
          </ul>
        </div>
      </Section>

      {stock && (
        <Section
          id="strength"
          title="지금 시장에서의 자리"
          description={`같은 시장의 시가총액 상위 종목과 수익률을 견준 순위입니다. 50이 가운데이고 99가 가장 강합니다. ${date(marketData.as_of_by_market[stock.market])} 종가로 계산했습니다.`}
          action={<Link href="/market" className="tap-area text-xs underline-offset-4 hover:underline">시장 전체 보기</Link>}
        >
          <div className="grid gap-4 md:grid-cols-2">
            <div className="rounded-xl border p-4">
              <h3 className="mb-3 text-sm font-medium">기간별 상대강도</h3>
              <dl className="grid grid-cols-[auto_1fr_auto_auto] items-center gap-x-3 gap-y-2.5 text-sm">
                {PERIODS.map((p) => (
                  <div key={p.label} className="col-span-4 grid grid-cols-subgrid items-center">
                    <dt className="text-muted-foreground">{p.label}</dt>
                    <dd><RsTrack now={stock[p.rs]} before={null} className="w-full" /></dd>
                    <dd className="w-[2ch] text-right font-semibold tabular-nums">{stock[p.rs] ?? "–"}</dd>
                    <dd className="w-16 text-right text-xs">{p.change && <Signed value={stock[p.change]} />}</dd>
                  </div>
                ))}
              </dl>
              <p className="mt-3 text-xs text-muted-foreground">1년 고점보다 <Signed value={stock.from_high} />. 오른쪽 끝은 그 기간의 수익률입니다.</p>
            </div>
            <div className="rounded-xl border p-4">
              <h3 className="mb-3 text-sm font-medium">업종 {stock.industry ?? "분류 없음"}</h3>
              {industry ? (
                <>
                  <p className="text-sm"><StageMark stage={industry.stage} className="font-medium" /> <span className="text-muted-foreground">{STAGE_TEXT[industry.stage]}</span></p>
                  <p className="mt-1 text-xs text-muted-foreground tabular-nums">{num(industry.stocks)}종목의 RS 중앙값 {num(industry.rs, 1)}, 한 달 전 {num(industry.rs_month_ago, 1)}</p>
                  {peers.length > 0 && (
                    <>
                      <h4 className="mt-4 mb-1.5 text-xs text-muted-foreground">같은 업종에서 강한 종목</h4>
                      <ul className="flex flex-wrap gap-x-4 gap-y-1.5 text-sm">
                        {peers.slice(0, 6).map((p) => (
                          <li key={p.ticker}><StockName name={p.name} ticker={p.ticker} linked={reportedTickers.has(p.ticker)} /> <span className="text-xs font-semibold tabular-nums">{p.rs}</span></li>
                        ))}
                      </ul>
                    </>
                  )}
                </>
              ) : <p className="text-sm text-muted-foreground">종목이 5개보다 적은 업종은 흐름을 매기지 않습니다.</p>}
            </div>
          </div>
        </Section>
      )}
    </>
  )
}
