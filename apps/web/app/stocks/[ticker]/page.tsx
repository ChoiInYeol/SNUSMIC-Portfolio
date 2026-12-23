import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import { Skeleton } from "@workspace/ui/components/skeleton"
import type { Metadata } from "next"
import Link from "next/link"
import { notFound } from "next/navigation"
import { Suspense } from "react"

import { KpiList } from "@/components/kpi"
import { RsTrack } from "@/components/market/rs-track"
import { StageMark, STAGE_TEXT } from "@/components/market/stage"
import { PageHeader } from "@/components/page-header"
import { Hit, ISSUE, Sources, STANCE, Target } from "@/components/report-cells"
import { Section } from "@/components/section"
import { Signed } from "@/components/signed"
import { CallLegend, callScale, CallTrack } from "@/components/stock/call-track"
import { StockName } from "@/components/stock/stock-name"
import { bookStrategy, clubLabel, marketData, reportsData, stocksData } from "@/lib/data"
import { date, num, pct, price } from "@/lib/format"
import { compareReports, DEFAULT_SORT } from "@/lib/report-rows"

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
  return { title: s.name, description: `${s.name} 학회 리포트 ${s.reports.length}건의 목표가와 실제 주가, RS.` }
}

export default function StockPage({ params }: PageProps<"/stocks/[ticker]">) {
  return <Suspense fallback={<Skeleton className="h-96 w-full" />}><Stock params={params} /></Suspense>
}

async function Stock({ params }: Pick<PageProps<"/stocks/[ticker]">, "params">) {
  const { ticker } = await params
  const s = load(ticker)
  if (!s) notFound()
  const { reports, latest, stock, industry, held } = s
  const at = callScale(reports)
  const peers = industry?.leaders.filter((p) => p.ticker !== ticker) ?? []

  return (
    <>
      <nav aria-label="경로" className="mb-3 text-xs text-muted-foreground">
        <Link href="/reports#reports" className="tap-area underline-offset-4 hover:underline">리포트</Link> / {s.name}
      </nav>
      <PageHeader
        title={s.name}
        description={`${s.clubs.map(clubLabel).join(", ")} 리포트`}
        meta={`${s.market === "US" ? "미국" : "국내"} ${ticker}${stock?.industry ? `, ${stock.industry}` : ""}, ${date(reportsData.as_of)} 종가 기준`}
      />

      <KpiList
        items={[
          { label: "학회 리포트", value: `${num(reports.length)}건`, detail: `학회 ${s.clubs.length}곳, 최근 ${date(latest.date)}` },
          { label: "목표가 도달", value: s.targeted ? `${s.hits} / ${s.targeted}` : "–", detail: s.targeted ? "목표가가 있는 리포트 기준" : "목표가 없음" },
          { label: "RS (상대강도)", value: stock ? stock.rs : "–", detail: stock ? `한 달 전 ${stock.rs_month_ago ?? "–"}, 최고 99` : "시가총액 상위 종목만 제공" },
          { label: "모델 포트폴리오", value: held ? pct(held.weight_pct, 1, false) : "미보유", detail: held && <>수익률 <Signed value={held.return_pct} /></> },
        ]}
      />

      <Section id="calls" title="목표가와 실제 주가" description="발간일 주가 대비 등락률입니다. 24개월 이후 도달한 경우도 도달로 표시합니다.">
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
                  <TableHead scope="col" className="w-1/3">발간 후 주가</TableHead>
                  <TableHead scope="col" className="text-right">목표가</TableHead>
                  <TableHead scope="col" className="text-right">24개월 최고</TableHead>
                  <TableHead scope="col" className="text-right">현재 수익률</TableHead>
                  <TableHead scope="col">도달 여부</TableHead>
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
          title="RS (상대강도)"
          description="시가총액 상위 종목과 비교한 수익률 순위입니다. 99가 가장 강합니다."
          action={<Link href="/market" className="tap-area text-xs underline-offset-4 hover:underline">시장 보기</Link>}
        >
          <div className="grid gap-4 md:grid-cols-2">
            <div className="rounded-xl border p-4">
              <h3 className="mb-3 text-sm font-medium">기간별 RS와 수익률</h3>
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
              <p className="mt-3 text-xs text-muted-foreground">52주 최고가 대비 <Signed value={stock.from_high} /></p>
            </div>
            <div className="rounded-xl border p-4">
              <h3 className="mb-3 text-sm font-medium">{stock.industry ? `${stock.industry} 업종` : "업종 분류 없음"}</h3>
              {industry ? (
                <>
                  <p className="text-sm"><StageMark stage={industry.stage} className="font-medium" /> <span className="text-muted-foreground">{STAGE_TEXT[industry.stage]}</span></p>
                  <p className="mt-1 text-xs text-muted-foreground tabular-nums">{num(industry.stocks)}종목 RS 중앙값 {num(industry.rs)} (한 달 전 {num(industry.rs_month_ago)})</p>
                  {peers.length > 0 && (
                    <>
                      <h4 className="mt-4 mb-1.5 text-xs text-muted-foreground">업종 내 RS 상위</h4>
                      <ul className="flex flex-wrap gap-x-4 gap-y-1.5 text-sm">
                        {peers.slice(0, 6).map((p) => (
                          <li key={p.ticker}><StockName name={p.name} ticker={p.ticker} /> <span className="text-xs font-semibold tabular-nums">{p.rs}</span></li>
                        ))}
                      </ul>
                    </>
                  )}
                </>
              ) : <p className="text-sm text-muted-foreground">5종목 미만 업종은 제공하지 않습니다.</p>}
            </div>
          </div>
        </Section>
      )}
    </>
  )
}
