import type { Metadata } from "next"
import Link from "next/link"

import { EventStudySection } from "@/components/event-study-section"
import { ReportTable } from "@/components/report-table"
import { IndustryScores } from "@/components/reports/industry-scores"
import { LATER } from "@/components/reports/later"
import { Section } from "@/components/section"
import { VerdictWall } from "@/components/verdict-wall"
import { clubsData, reportPreview, reportsData, sectorOf, shareOf, statsData } from "@/lib/data"
import { date } from "@/lib/format"
import { storiesOf } from "@/lib/report-filter"
import { industriesOf, industryLookup, industryScores } from "@/lib/report-industries"
import { seedOf, tally, wallRows } from "@/lib/wall"

export const metadata: Metadata = {
  title: "리포트 성적표",
  description: "대학 투자학회 매수 리포트의 목표가 도달률과 발간 후 수익률.",
}

const FEW = 10 // reports below which an industry's numbers say little

export default function ReportsPage() {
  const clubs = clubsData.clubs.map((c) => ({ key: c.key, label: c.label }))
  const wall = wallRows(reportsData.reports)
  const industries = industriesOf(reportsData.reports, shareOf)
  const scores = industryScores(wall, industryLookup(industries), (market, name) => sectorOf(market, name)?.score.median_return_1y_pct ?? null)
  const best = scores.filter((i) => i.name && i.hit && i.reports >= FEW).sort((a, b) => b.hit!.mid - a.hit!.mid).slice(0, 3).map((i) => i.name)

  return (
    <>
      <VerdictWall
        heading={
          <header className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
            <div className="flex flex-col gap-1">
              <h1 className="text-xl font-bold tracking-tight sm:text-2xl">대학 투자학회 리포트 성적표</h1>
              <p className="text-xs text-muted-foreground">한 칸이 매수 리포트 한 건, 색은 발간 후 수익률입니다.</p>
            </div>
            <p className="text-xs text-muted-foreground tabular-nums">
              {date(reportsData.as_of)} 종가 기준. <Link href="/clubs" className="tap-area text-foreground underline underline-offset-4">학회 비교</Link>, <Link href="/stats" className="tap-area text-foreground underline underline-offset-4">2배 상승 종목 분석</Link>
            </p>
          </header>
        }
        seed={seedOf(wall)} stories={storiesOf(wall)} score={{ now: tally(wall, "now"), peak: tally(wall, "peak") }} clubs={clubs} industries={industries}
      />

      <Section id="reports" className={LATER} title="전체 리포트" description="수익률은 발간일 종가 대비입니다.">
        <ReportTable {...reportPreview(reportsData.reports)} clubs={clubs} industries={industries} caption="학회 리포트 목록과 발간 후 성적" />
      </Section>

      <Section id="industries" className={LATER} title="업종별 성적" description={`${best.join(", ")} 순으로 목표가에 자주 도달했습니다. 선은 95% 신뢰구간으로, 리포트가 적을수록 깁니다.`}>
        <IndustryScores rows={scores} few={FEW} average={clubsData.all.hit_rate_pct} caption="업종별 매수 리포트의 목표가 도달률과 수익률" />
      </Section>

      <EventStudySection study={statsData.event_study} />
    </>
  )
}
