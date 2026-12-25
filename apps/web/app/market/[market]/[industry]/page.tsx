import { Skeleton } from "@workspace/ui/components/skeleton"
import type { Metadata } from "next"
import Link from "next/link"
import { notFound } from "next/navigation"
import { Suspense } from "react"

import { TimeChart } from "@/components/charts/time-chart"
import { KpiList } from "@/components/kpi"
import { IndustryCalls } from "@/components/market/industry-calls"
import { IndustryStocks } from "@/components/market/industry-stocks"
import { StageDot, StageMark, STAGE_NAME, STAGE_TEXT } from "@/components/market/stage"
import { PageHeader } from "@/components/page-header"
import { Section } from "@/components/section"
import { Signed } from "@/components/signed"
import { clubsData, industryOf, marketData, reportsData, rsHistoryData, sectorOf, sectorsData, stockOf, universeData } from "@/lib/data"
import { date, num, pct } from "@/lib/format"
import { around, tally } from "@/lib/industry"
import { industryPath } from "@/lib/links"
import { marksOf } from "@/lib/marks"
import { MARKET_NAME, RS_TEXT, weeksOnSide } from "@/lib/rotation"
import type { Industry, Market, Sector, Share } from "@/lib/schemas"
import type { Listed } from "@/lib/screen"

type Props = PageProps<"/market/[market]/[industry]">

async function load(params: Props["params"]) {
  const { market: code, industry } = await params
  const market: Market | null = code === "kr" ? "KR" : code === "us" ? "US" : null, name = decodeURIComponent(industry)
  const shares = market ? universeData.shares.filter((s) => s.market === market && s.industry === name) : []
  return market && shares.length ? { market, name, shares, now: industryOf(market, name), line: sectorOf(market, name) } : null
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const found = await load(params)
  if (!found) return { title: "업종" }
  return { title: `${found.name} 업종`, description: `${MARKET_NAME[found.market]} ${found.name} 업종이 지금 강한지, 지난 3년 주가와 종목 ${found.shares.length}개, 학회 리포트 성적을 봅니다.` }
}

export default function IndustryPage({ params }: Props) {
  return <Suspense fallback={<Skeleton className="h-96 w-full" />}><IndustryDetail params={params} /></Suspense>
}

/** A share too small to be ranked is listed with its name and price alone. */
const listed = ({ market, ticker, name, industry }: Share): Listed => stockOf(ticker) ?? {
  market, ticker, name, industry, rs: null, rs_month_ago: null, rs_12m: null, rs_6m: null, rs_3m: null, rs_1m: null, size: null,
  earnings: null, book: null, roe: null, growth: null, foreign: null, dividend: null, return_1m: null, return_3m: null, return_12m: null, from_high: null,
}

async function IndustryDetail({ params }: Pick<Props, "params">) {
  const found = await load(params)
  if (!found) notFound()
  const { market, name, shares, now, line } = found
  const peers = marketData.industries.filter((i) => i.market === market).sort((a, b) => b.rs - a.rs), rank = peers.findIndex((i) => i.name === name)
  const tickers = shares.map((s) => s.ticker), names = new Map(shares.map((s) => [s.ticker, s.name]))
  // A report keeps the name its share had that day; on this page a share has one name, today's.
  const reports = reportsData.reports.flatMap((r) => { const today = names.get(r.ticker); return today ? [{ ...r, name: today }] : [] }).sort((a, b) => ((a.date ?? "") < (b.date ?? "") ? 1 : -1))

  return (
    <>
      <nav aria-label="현재 위치" className="mb-3 text-xs text-muted-foreground">
        <Link href={`/market?${new URLSearchParams({ ...(market === "US" && { market }), ...(now && { at: name }) })}`} className="tap-area underline-offset-4 hover:underline">{MARKET_NAME[market]} 시장</Link><span aria-hidden> / </span><span aria-current="page">{name}</span>
      </nav>
      <PageHeader
        title={name}
        description={now
          ? <><StageMark stage={now.stage} className="me-2 font-semibold text-foreground" />{STAGE_TEXT[now.stage]}입니다. {RS_TEXT}</>
          : `시가총액이 큰 종목이 5개보다 적어 업종의 RS와 수익률은 계산하지 않습니다. ${RS_TEXT}`}
        meta={`${MARKET_NAME[market]} ${num(shares.length)}종목, ${date(marketData.as_of_by_market[market])} 종가 기준`}
      />
      {now && line && <><State now={now} line={line} rank={rank + 1} of={peers.length} /><Past line={line} /></>}
      <IndustryStocks
        market={market} name={name} stocks={shares.map(listed)} marks={marksOf(tickers)}
        lines={Object.fromEntries(tickers.flatMap((t) => (rsHistoryData.shares[t] ? [[t, rsHistoryData.shares[t]]] : [])))}
      />
      {reports.length > 0 && <IndustryCalls name={name} score={tally(reports)} all={clubsData.all} reports={reports} />}
      <Neighbours title={now ? "RS 순위가 비슷한 업종" : "RS가 높은 업종"} items={around(peers.map((p, i) => ({ ...p, rank: i + 1 })), rank, 4)} />
    </>
  )
}

function State({ now, line, rank, of }: { now: Industry; line: Sector; rank: number; of: number }) {
  const weeks = weeksOnSide(line.rs, now.rs)
  const since = weeks == null ? "3년 내내" : weeks ? `${weeks}주째` : "이번 주부터"
  return (
    <KpiList
      items={[
        { label: "업종 RS (종목의 가운데 값)", value: num(now.rs), detail: <>한 달 전 {num(now.rs_month_ago)}, <span className="whitespace-nowrap">{since} 50 {now.rs >= 50 ? "이상" : "미만"}</span></> },
        { label: "RS 순위", value: `${rank}위`, detail: `${MARKET_NAME[now.market]} 업종 ${of}개 중` },
        { label: "3개월 수익률 (가운데 값)", value: <Signed value={now.return_3m} />, detail: <>1개월 <Signed value={now.return_1m} /></> },
        { label: "50일선 위 종목", value: pct(line.breadth.at(-1), 0, false), detail: `${date(sectorsData.weeks[now.market].at(-1))} 기준` },
      ]}
    />
  )
}

function Past({ line }: { line: Sector }) {
  const { market, name } = line
  const from = Math.max(0, line.index.findIndex((v) => v != null)) // both lines count from the week the industry's own begins
  return (
    <Section id="past" title={from ? "주가 추이" : "3년 주가 추이"}
      description="지금 이 업종에 있는 종목을 같은 비중으로 담았을 때의 수익률입니다. 지금 남아 있는 종목만 계산해 실제보다 높을 수 있습니다.">
      <TimeChart
        label={`${name} 업종과 ${MARKET_NAME[market]} 종목 평균의 수익률, 업종 RS, 50일선 위 종목 비율`} dates={sectorsData.weeks[market].slice(from)} format="points" scale="percent" stats className="h-[26rem] sm:h-[30rem]"
        shade={{ on: line.rs.slice(from).map((v) => (v != null && v >= 50 ? 1 : 0)), label: "RS 50 이상", color: "--chart-1" }}
        series={[
          { key: "industry", label: "이 업종", color: "--chart-1", values: line.index.slice(from), width: 3 },
          { key: "market", label: `${MARKET_NAME[market]} 종목 평균`, color: "--chart-muted", values: sectorsData.all[market].slice(from) },
          { key: "rs", label: "업종 RS", color: "--chart-1", values: line.rs.slice(from), pane: 1, format: "rank", range: [0, 100] },
          { key: "breadth", label: "50일선 위 종목", color: "--chart-1", values: line.breadth.slice(from), pane: 2, format: "share", range: [0, 100] },
        ]}
      />
    </Section>
  )
}

/** The way on: the industries just stronger and just weaker than this one. */
function Neighbours({ title, items }: { title: string; items: (Industry & { rank: number })[] }) {
  return (
    <Section id="next" title={title}>
      <ul className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {items.map((i) => (
          <li key={i.name}>
            <Link href={industryPath(i.market, i.name)} prefetch={false} className="flex h-full flex-col gap-2 rounded-xl border bg-card p-3 outline-none hover:border-foreground/30 focus-visible:ring-2 focus-visible:ring-ring sm:p-4">
              <span className="text-xs text-muted-foreground tabular-nums">{i.rank}위</span>
              <span className="text-sm font-medium">{i.name}</span>
              <span className="mt-auto flex items-baseline justify-between gap-2 text-xs text-muted-foreground">
                <span className="inline-flex items-center gap-1.5"><StageDot stage={i.stage} />{STAGE_NAME[i.stage]}</span>
                <span>RS <span className="text-base font-semibold text-foreground tabular-nums">{num(i.rs)}</span></span>
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </Section>
  )
}
