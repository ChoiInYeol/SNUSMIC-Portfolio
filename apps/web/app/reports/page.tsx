import type { Metadata } from "next"
import Link from "next/link"

import { EventStudySection } from "@/components/event-study-section"
import { KpiList } from "@/components/kpi"
import { PageHeader } from "@/components/page-header"
import { ReportTable } from "@/components/report-table"
import { Section } from "@/components/section"
import { Signed } from "@/components/signed"
import { VerdictWall } from "@/components/verdict-wall"
import { clubsData, reportPreview, reportsData, statsData } from "@/lib/data"
import { date, num, pct } from "@/lib/format"

export const metadata: Metadata = {
  title: "리포트 성적표",
  description: "대학 투자학회 매수 리포트의 목표가 도달률과 발간 후 수익률.",
}

export default function ReportsPage() {
  const all = clubsData.all
  const ranked = [...clubsData.clubs].sort((a, b) => (b.score.hit_rate_pct ?? 0) - (a.score.hit_rate_pct ?? 0))
  const clubs = clubsData.clubs.map((c) => ({ key: c.key, label: c.label }))

  return (
    <>
      <PageHeader
        title="리포트 성적표"
        description={`대학 투자학회 ${clubs.length}곳의 매수 리포트를 발간 후 주가로 채점합니다. 대상은 2019년 7월 이후 ${num(all.reports)}건입니다.`}
        meta={<>{date(reportsData.as_of)} 종가 기준. <Link href="/clubs" className="tap-area underline underline-offset-4">학회 비교</Link>, <Link href="/stats" className="tap-area underline underline-offset-4">2배 상승 종목 분석</Link></>}
      />

      <KpiList
        items={[
          { label: "채점한 매수 리포트", value: `${num(all.reports)}건`, detail: `시세 확보 ${num(all.priced)}건` },
          { label: "목표가 도달률", value: pct(all.hit_rate_pct, 1, false), detail: `${num(all.with_target)}건 중 ${num(all.target_hits)}건 도달` },
          { label: "발간 후 수익률 (중앙값)", value: <Signed value={all.median_return_pct} />, detail: `승률 ${pct(all.win_rate_pct, 1, false)}` },
          { label: "1년 수익률 (중앙값)", value: <Signed value={all.median_return_1y_pct} />, detail: `1년이 지난 ${num(all.matured_1y)}건 기준` },
        ]}
      />

      <Section
        id="wall"
        title="리포트별 수익률"
        description="한 칸이 리포트 한 건입니다."
      >
        <VerdictWall clubs={clubs} />
      </Section>

      <EventStudySection study={statsData.event_study} />

      <Section
        title="학회별 목표가 도달률"
        action={<Link href="/clubs" className="tap-area text-xs underline-offset-4 hover:underline">학회 비교</Link>}
      >
        <ol className="grid gap-px overflow-hidden rounded-xl border bg-border sm:grid-cols-2 lg:grid-cols-3">
          {ranked.map((c, i) => (
            <li key={c.key} value={i + 1} className="flex items-center gap-3 bg-card px-4 py-2.5 text-sm">
              <span className="w-4 text-xs text-muted-foreground tabular-nums">{i + 1}</span>
              <Link href={`/clubs/${c.key}`} className="tap-area flex-1 font-medium underline-offset-4 hover:underline">{c.label}</Link>
              <span className="font-semibold tabular-nums">{pct(c.score.hit_rate_pct, 1, false)}</span>
              <span className="w-12 text-right text-xs text-muted-foreground tabular-nums">{num(c.score.reports)}건</span>
            </li>
          ))}
        </ol>
      </Section>

      <Section id="reports" title="전체 리포트" description="수익률은 발간일 종가 대비입니다.">
        <ReportTable {...reportPreview(reportsData.reports)} clubs={clubs} caption="학회 리포트 목록과 발간 후 성적" />
      </Section>
    </>
  )
}
