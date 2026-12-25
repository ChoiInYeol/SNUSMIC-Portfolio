import type { Metadata } from "next"
import Link from "next/link"
import { notFound } from "next/navigation"
import { Suspense } from "react"
import { cn } from "@workspace/ui/lib/utils"

import { KpiList } from "@/components/kpi"
import { ReportTable } from "@/components/report-table"
import { IndustryScores } from "@/components/reports/industry-scores"
import { LATER } from "@/components/reports/later"
import { Swatch } from "@/components/reports/swatch"
import { YearPanels } from "@/components/reports/year-panels"
import { Section } from "@/components/section"
import { Signed } from "@/components/signed"
import { StockName } from "@/components/stock/stock-name"
import { VerdictWall } from "@/components/verdict-wall"
import { beatShare, byReturn, clubScores, verdictOf, yearScores } from "@/lib/club-scores"
import { clubsData, reportPreview, reportsData, shareOf } from "@/lib/data"
import { date, num, pct } from "@/lib/format"
import { storiesOf } from "@/lib/report-filter"
import { industriesOf, industryLookup, industryScores } from "@/lib/report-industries"
import type { Report } from "@/lib/schemas"
import { resultOf, seedOf, tally, wallRows } from "@/lib/wall"

type Props = PageProps<"/clubs/[club]">
const FEW = 5 // one club writes less about an industry than all six: fewer reports than this say nothing
const CALLS = 5

export function generateStaticParams() {
  return clubsData.clubs.map((c) => ({ club: c.key }))
}

const month = (day: string | null) => (day ? `${day.slice(0, 4)}년 ${Number(day.slice(5, 7))}월` : "")
const findClub = (key: string) => clubsData.clubs.find((c) => c.key === key)

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const club = findClub((await params).club)
  if (!club) return { title: "학회" }
  return { title: club.label, description: `${club.label} 매수 리포트 ${num(club.score.reports)}건의 목표가 도달률과 발간 후 수익률.` }
}

export default function ClubPage({ params }: Props) {
  return <Suspense fallback={<div className="-mx-4 -mt-8 h-svh bg-stage sm:mx-0 sm:mt-0 sm:rounded-2xl" />}><ClubReport params={params} /></Suspense>
}

async function ClubReport({ params }: Pick<Props, "params">) {
  const club = findClub((await params).club)
  if (!club) notFound()
  const everyone = wallRows(reportsData.reports), reports = reportsData.reports.filter((r) => r.club === club.key), wall = wallRows(reports)
  const industries = industriesOf(reports, shareOf), own = [{ key: club.key, label: club.label }]
  const score = clubScores(everyone, own)[0]!, lead = score.hit && score.usual !== null ? score.hit.mid - score.usual : null, calls = byReturn(wall)
  const usual = new Map(yearScores(everyone).map((y) => [y.year, y]))

  return (
    <>
      <VerdictWall
        club={club.key} seed={seedOf(wall)} stories={storiesOf(wall)} score={{ now: tally(wall, "now"), peak: tally(wall, "peak") }} clubs={own} industries={industries}
        heading={
          <header className="flex flex-col gap-3">
            <nav aria-label="학회" className="-mx-3.5 flex gap-1 overflow-x-auto px-1 text-xs [scrollbar-width:none] sm:-mx-2.5 sm:flex-wrap sm:px-0">
              <Link href="/clubs" className="shrink-0 rounded-full px-2.5 py-1 text-muted-foreground outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring">학회 비교</Link>
              {clubsData.clubs.map((c) => (
                <Link key={c.key} href={`/clubs/${c.key}`} aria-current={c.key === club.key ? "page" : undefined} className={cn("shrink-0 rounded-full px-2.5 py-1 text-muted-foreground outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring", c.key === club.key && "bg-muted font-medium text-foreground")}>{c.label}</Link>
              ))}
            </nav>
            <div className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
              <h1 className="text-xl font-bold tracking-tight sm:text-2xl">{club.label}</h1>
              <p className="text-xs text-muted-foreground tabular-nums">{date(clubsData.as_of)} 종가 기준</p>
            </div>
            <p className="-mt-1 text-xs/relaxed text-muted-foreground tabular-nums">
              {month(club.first_date)}부터 리포트 {num(club.total_reports)}건을 냈습니다. 아래 네모 하나가 {club.archive_reports > 0 ? "2019년 7월 이후 낸" : "그중"} 매수 리포트 한 건입니다. 누르면 발간 후 주가를 보여 줍니다.
            </p>
          </header>
        }
      />

      <Section title="다른 학회와 비교">
        <KpiList
          items={[
            { label: "목표가 도달률", value: pct(score.hit?.mid, 1, false), detail: lead !== null && `같은 해 평균보다 ${Math.abs(lead).toFixed(1)}%p ${lead < 0 ? "낮음" : "높음"}, ${verdictOf(score) ? "뚜렷한 차이" : "우연일 수 있음"}` },
            { label: "지수보다 더 오른 리포트", value: pct(score.beat?.mid, 1, false), detail: `발간일부터 지금까지, 전체 학회 ${pct(beatShare(everyone), 1, false)}` },
            { label: "1년 뒤 수익률 (가운데 값)", value: <Signed value={club.score.median_return_1y_pct} />, detail: `전체 학회 ${pct(clubsData.all.median_return_1y_pct)}` },
            { label: "평균 수익률", value: <Signed value={score.mean} />, detail: <span>가장 많이 오른 {num(score.left)}건을 뺀 평균은 <Signed value={score.rest} /></span> },
          ]}
        />
        <div className="mt-6">
          <YearPanels
            panels={[{ key: club.key, label: "연도별 목표가 도달률", years: score.years }]} all={[...usual.values()]} name="이 학회" caption={`${club.label} 연도별 성적`}
            table={{
              head: ["연도", "리포트", "목표가 도달률", "전체 학회 도달률", "현재 수익률 (가운데 값)", "1년 뒤 수익률 (가운데 값)"],
              rows: club.yearly.map((y) => {
                const all = usual.get(y.year)
                return [String(y.year), `${num(y.reports)}건`, pct(y.hit_rate_pct, 0, false), pct(all?.n ? (all.hits / all.n) * 100 : null, 0, false), <Signed key="now" value={y.median_return_pct} />, <Signed key="year" value={y.median_return_1y_pct} />]
              }),
            }}
          />
        </div>
      </Section>

      <Section className={LATER} title="가장 많이 오르고 내린 리포트">
        <div className="grid gap-6 md:grid-cols-2">
          <Calls label="가장 많이 오른 리포트" rows={calls.slice(0, CALLS)} />
          <Calls label="가장 많이 내린 리포트" rows={calls.slice(-CALLS).reverse()} />
        </div>
      </Section>

      <Section className={LATER} title="업종별 성적" description="세로선은 이 학회의 평균입니다. 점이 비어 있거나 양옆의 선이 길면 리포트가 적어 우연일 수 있습니다.">
        <IndustryScores rows={industryScores(wall, industryLookup(industries))} few={FEW} average={score.hit?.mid ?? null} caption={`${club.label} 업종별 목표가 도달률과 수익률`} />
      </Section>

      <Section id="reports" className={LATER} title="전체 리포트">
        <ReportTable {...reportPreview(reports)} clubs={own} industries={industries} caption={`${club.label} 리포트 목록과 발간 후 수익률`} onlyClub={club.key} />
      </Section>
    </>
  )
}

function Calls({ label, rows }: { label: string; rows: Report[] }) {
  return (
    <ol aria-label={label} className="flex min-w-0 flex-col divide-y rounded-xl border text-sm">
      {rows.map((r) => (
        <li key={r.id} className="flex items-center gap-2.5 px-3 py-2">
          <Swatch look={resultOf(r, "now")} />
          <span className="min-w-0 flex-1 truncate font-medium"><StockName name={r.name} ticker={r.ticker} /></span>
          <span className="text-xs text-muted-foreground tabular-nums">{date(r.date)}</span>
          <Signed value={r.return_pct} className="min-w-18 text-right font-medium" />
        </li>
      ))}
    </ol>
  )
}
