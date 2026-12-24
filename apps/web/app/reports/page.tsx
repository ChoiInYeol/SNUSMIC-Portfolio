import type { Metadata } from "next"
import Link from "next/link"

import { EventStudySection } from "@/components/event-study-section"
import { PageHeader } from "@/components/page-header"
import { ReportTable } from "@/components/report-table"
import { IndustryScores } from "@/components/reports/industry-scores"
import { LATER } from "@/components/reports/later"
import { Section } from "@/components/section"
import { clubsData, reportPreview, reportsData, sectorOf, shareOf, statsData } from "@/lib/data"
import { date, num } from "@/lib/format"
import { industriesOf, industryLookup, industryScores } from "@/lib/report-industries"
import { wallRows } from "@/lib/wall"

export const metadata: Metadata = {
  title: "리포트",
  description: "대학 투자학회 리포트 목록, 목표가 도달률과 발간 후 수익률.",
}

const FEW = 10 // reports below which an industry's numbers say little
const LINK = "tap-area text-foreground underline underline-offset-4"

export default function ReportsPage() {
  const industries = industriesOf(reportsData.reports, shareOf)
  const scores = industryScores(wallRows(reportsData.reports), industryLookup(industries), (market, name) => sectorOf(market, name)?.score.median_return_1y_pct ?? null)
  const best = scores.filter((i) => i.name && i.hit && i.reports >= FEW).sort((a, b) => b.hit!.mid - a.hit!.mid).slice(0, 3).map((i) => i.name)

  return (
    <>
      <PageHeader
        title="리포트"
        description={`대학 투자학회 ${clubsData.clubs.length}곳의 리포트 ${num(reportsData.reports.length)}건입니다. 수익률은 발간일 종가 대비입니다.`}
        meta={<>{date(reportsData.as_of)} 종가 기준. <Link href="/clubs" className={LINK}>학회 비교</Link>, <Link href="/stats" className={LINK}>2배 상승 종목 분석</Link></>}
      />
      <section id="reports" aria-labelledby="reports-title" className="scroll-mt-16">
        <h2 id="reports-title" className="sr-only">전체 리포트</h2>
        <ReportTable
          {...reportPreview(reportsData.reports)} clubs={clubsData.clubs.map((c) => ({ key: c.key, label: c.label }))} industries={industries}
          caption="학회 리포트 목록과 발간 후 성적"
        />
      </section>

      <Section id="industries" className={LATER} title="업종별 성적" description={`${best.join(", ")} 순으로 목표가에 자주 도달했습니다. 선은 95% 신뢰구간으로, 리포트가 적을수록 깁니다.`}>
        <IndustryScores rows={scores} few={FEW} average={clubsData.all.hit_rate_pct} caption="업종별 매수 리포트의 목표가 도달률과 수익률" />
      </Section>

      <EventStudySection study={statsData.event_study} />
    </>
  )
}
