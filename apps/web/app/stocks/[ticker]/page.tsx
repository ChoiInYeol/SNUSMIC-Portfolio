import { Skeleton } from "@workspace/ui/components/skeleton"
import type { Metadata } from "next"
import Link from "next/link"
import { notFound, permanentRedirect } from "next/navigation"
import { Suspense } from "react"
import { preload } from "react-dom"

import { RsTrack } from "@/components/market/rs-track"
import { Section } from "@/components/section"
import { Signed } from "@/components/signed"
import { ChartPanel } from "@/components/stock/chart-panel"
import { IndustryCard } from "@/components/stock/industry-card"
import { CHART_HEIGHT } from "@/components/stock/price-chart"
import { ReportList } from "@/components/stock/report-list"
import { RsHistory } from "@/components/stock/rs-history"
import { ShareHead } from "@/components/stock/share-head"
import { sharePage } from "@/components/stock/share-page"
import { hasStanding, Standing } from "@/components/stock/standing"
import { Remember } from "@/components/watch/remember"
import { shareOf } from "@/lib/data"
import { industryPath, stockPath } from "@/lib/links"
import { MARKET_NAME, RS_TEXT } from "@/lib/rotation"

const PERIODS = [
  { label: "12개월", rs: "rs_12m", change: "return_12m" },
  { label: "6개월", rs: "rs_6m", change: null },
  { label: "3개월", rs: "rs_3m", change: "return_3m" },
  { label: "1개월", rs: "rs_1m", change: "return_1m" },
] as const

export async function generateMetadata({ params }: PageProps<"/stocks/[ticker]">): Promise<Metadata> {
  const page = sharePage((await params).ticker)
  if (!page) return { title: "종목" }
  const { share } = page, title = page.title === share.ticker ? `${share.ticker}${page.fund ? " ETF" : ""}` : `${share.name} (${share.ticker})` // some US shares are known by their code alone
  const of = [share.symbol && "주가 차트", share.rs != null && "RS", share.industry && "업종", share.reports > 0 && `학회 리포트 ${share.reports}건`].filter(Boolean)
  return { title, description: `${title} ${of.join(", ")}` }
}

export default function StockPage({ params }: PageProps<"/stocks/[ticker]">) {
  return <Suspense fallback={<Loading />}><Stock params={params} /></Suspense>
}

function Loading() {
  return (
    <div aria-busy className="flex flex-col gap-6">
      <div className="flex flex-col gap-2"><Skeleton className="h-9 w-48" /><Skeleton className="h-4 w-32" /></div>
      <Skeleton className="h-14 w-56" />
      <Skeleton className={CHART_HEIGHT} />
    </div>
  )
}

async function Stock({ params }: Pick<PageProps<"/stocks/[ticker]">, "params">) {
  const { ticker: asked } = await params
  const page = sharePage(asked)
  if (!page) {
    // Codes get typed: nvda, brk.b.
    const code = asked.toUpperCase().replaceAll(".", "-")
    if (code !== asked && shareOf(code)) permanentRedirect(stockPath(code))
    notFound()
  }
  const { share, stock, industry, reports, rsHistory, sector } = page
  const { market, ticker, name } = share
  // The browser asks for the bars while the page's code still loads.
  if (share.symbol) preload(`/api/prices/${encodeURIComponent(ticker)}`, { as: "fetch", crossOrigin: "anonymous" })
  const targeted = reports.filter((r) => r.target_hit != null)

  return (
    <>
      <Remember ticker={ticker} />
      <ShareHead page={page} />

      <section aria-labelledby="chart-title">
        <h2 id="chart-title" className="sr-only">주가 차트</h2>
        {share.symbol
          ? <ChartPanel ticker={ticker} name={name} market={market} reports={reports} long={page.long} index={page.index} sector={sector} />
          : <p className="rounded-xl border border-dashed px-4 py-10 text-center text-sm text-balance text-muted-foreground">상장폐지나 합병으로 거래가 끝나 주가가 없습니다.</p>}
        {share.symbol && !stock && !page.fund && <p className="mt-6 text-sm text-muted-foreground">RS와 순위는 시가총액이 큰 종목만 계산해 이 종목에는 없습니다.</p>}
      </section>

      {stock && (
        <Section id="strength" title="RS (상대강도)" description={`${RS_TEXT} 최근 3개월 수익률을 더 크게 반영합니다.`}>
          <div className="grid gap-x-12 gap-y-8 md:grid-cols-[3fr_2fr]">
            {rsHistory && <RsHistory name={name} {...rsHistory} />}
            <div className="grid grid-cols-[auto_1fr_auto_auto] content-start items-center gap-x-4 gap-y-3 text-sm">
              <p aria-hidden className="col-span-4 -mb-1 grid grid-cols-subgrid text-xs text-muted-foreground"><span>기간별</span><span className="col-start-3 text-right">RS</span><span className="text-right">수익률</span></p>
              <dl className="col-span-4 grid grid-cols-subgrid gap-y-3" aria-label="기간별 RS와 수익률">
                {PERIODS.map((p) => (
                  <div key={p.label} className="col-span-4 grid grid-cols-subgrid items-center">
                    <dt className="text-muted-foreground">{p.label}</dt>
                    <dd aria-hidden><RsTrack now={stock[p.rs]} before={null} className="w-full" /></dd>
                    <dd className="w-[2ch] text-right font-semibold tabular-nums"><span className="sr-only">RS </span>{stock[p.rs] ?? "–"}</dd>
                    <dd className="w-16 text-right text-xs">{p.change && <><span className="sr-only">수익률 </span><Signed value={stock[p.change]} /></>}</dd>
                  </div>
                ))}
              </dl>
            </div>
          </div>
        </Section>
      )}

      {stock && (hasStanding(stock) || industry) && (
        <div className="mt-12 grid items-start gap-x-12 gap-y-12 md:grid-cols-2">
          {hasStanding(stock) && (
            <Section id="standing" title="시장에서의 순위" description={`시가총액이 큰 ${MARKET_NAME[market]} 종목들과 비교했습니다.`}>
              <Standing stock={stock} smallest={page.smallest} />
            </Section>
          )}
          {industry && (
            <Section
              id="industry" title={`${industry.name} 업종`} className="mt-0"
              action={<Link href={industryPath(market, industry.name)} prefetch={false} className="tap-area text-xs underline-offset-4 hover:underline">업종 자세히 보기</Link>}
            >
              <IndustryCard industry={industry} stock={stock} />
            </Section>
          )}
        </div>
      )}

      {reports.length > 0 && (
        <Section id="reports" title="학회 리포트" description={`수익률은 발간일 종가에 샀을 때 기준입니다.${targeted.length ? ` 목표가가 있는 ${targeted.length}건 중 ${targeted.filter((r) => r.target_hit).length}건이 목표가에 닿았습니다.` : ""}`}>
          <ReportList name={name} reports={reports} charted={Boolean(share.symbol)} />
        </Section>
      )}
    </>
  )
}
