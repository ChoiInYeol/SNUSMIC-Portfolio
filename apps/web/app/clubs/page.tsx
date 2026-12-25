import type { Metadata } from "next"
import Link from "next/link"

import { PageHeader } from "@/components/page-header"
import { ClubTable } from "@/components/reports/club-table"
import { Interval } from "@/components/reports/interval"
import { LATER } from "@/components/reports/later"
import { SpectrumLegend } from "@/components/reports/spectrum"
import { WithoutBest } from "@/components/reports/without-best"
import { YearPanels } from "@/components/reports/year-panels"
import { Section } from "@/components/section"
import { SectionNav } from "@/components/section-nav"
import { clubScores, verdictOf, yearScores } from "@/lib/club-scores"
import { clubsData, reportsData } from "@/lib/data"
import { date } from "@/lib/format"
import { wallRows } from "@/lib/wall"

export const metadata: Metadata = {
  title: "학회 비교",
  description: "대학 투자학회 6곳이 낸 매수 리포트의 목표가 도달률과 수익률 비교.",
}

export default function ClubsPage() {
  const rows = wallRows(reportsData.reports), published = new Map(clubsData.clubs.map((c) => [c.key, c.score]))
  const clubs = clubScores(rows, clubsData.clubs.map((c) => ({ key: c.key, label: c.label })))
  const lead = (c: (typeof clubs)[number]) => (c.hit?.mid ?? 0) - (c.usual ?? 0), order = [...clubs].sort((a, b) => lead(b) - lead(a))
  const good = order.filter((c) => verdictOf(c) > 0).map((c) => c.label)

  return (
    <>
      <SectionNav current="/clubs" />
      <PageHeader
        title="학회 비교"
        description="대학 투자학회 6곳이 2019년 7월 이후 낸 매수 리포트의 성적을 비교합니다."
        meta={<>{date(clubsData.as_of)} 종가 기준. <Link href="/?group=club" className="tap-area underline underline-offset-4">리포트 한 건씩 보기</Link></>}
      />

      <Section
        title="학회별 성적" className="mt-0"
        description={`목표가 도달률은 같은 해에 나온 리포트끼리 비교했습니다. 평균보다 뚜렷이 높은 학회는 ${good.length ? `${good.join(", ")}입니다` : "없습니다"}. 지수를 이긴 비율은 발간일부터 지금까지 코스피, 코스닥, S&P 500 중 그 종목이 속한 시장의 지수보다 더 오른 리포트의 비율입니다.`}
      >
        <ul aria-label="범례" className="mb-3 flex flex-wrap gap-x-4 gap-y-1 text-[0.6875rem] text-muted-foreground">
          <li className="flex items-center gap-1.5"><Interval span={{ mid: 50, range: [0, 100] }} domain={[0, 100]} className="h-3 min-h-0 w-6" />선이 길수록 리포트가 적어 덜 확실함</li>
          <li className="flex items-center gap-1.5"><span aria-hidden className="h-3 w-0.5 rounded-full bg-foreground/70" />같은 해 리포트 평균</li>
        </ul>
        <ClubTable clubs={clubs.map((c) => ({ ...c, year: published.get(c.key)?.median_return_1y_pct ?? null }))} />
        <SpectrumLegend label="막대 색: 현재 수익률" className="mt-3" />
      </Section>

      <Section className={LATER} title="급등 종목을 뺀 수익률" description="학회마다 가장 많이 오른 리포트 5%를 빼고 평균 수익률을 다시 계산했습니다. 차이가 클수록 몇몇 급등 종목이 평균을 끌어올린 것입니다.">
        <WithoutBest clubs={clubs} />
      </Section>

      <Section className={LATER} title="연도별 목표가 도달률" description="최근에 나온 리포트는 목표가에 닿을 시간이 짧아 도달률이 낮게 나옵니다.">
        <YearPanels panels={order.map(({ key, label, years }) => ({ key, label, years }))} all={yearScores(rows)} caption="학회와 발간 연도별 목표가 도달률" className="grid-cols-2 lg:grid-cols-3" />
      </Section>
    </>
  )
}
