import type { Metadata } from "next"
import Link from "next/link"
import { notFound } from "next/navigation"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"

import { KpiList } from "@/components/kpi"
import { PageHeader } from "@/components/page-header"
import { ReportTable } from "@/components/report-table"
import { Section } from "@/components/section"
import { Signed } from "@/components/signed"
import { VerdictWall } from "@/components/verdict-wall"
import { clubsData, reportPreview, reportsData } from "@/lib/data"
import { date, num, pct } from "@/lib/format"

export const dynamicParams = false

export function generateStaticParams() {
  return clubsData.clubs.map((c) => ({ club: c.key }))
}

const findClub = (key: string) => clubsData.clubs.find((c) => c.key === key)

export async function generateMetadata({ params }: PageProps<"/clubs/[club]">): Promise<Metadata> {
  const club = findClub((await params).club)
  if (!club) return { title: "학회" }
  return { title: club.label, description: `${club.label} 매수 리포트 ${num(club.score.reports)}건의 목표가 도달률과 발간 후 수익률.` }
}

export default async function ClubPage({ params }: PageProps<"/clubs/[club]">) {
  const club = findClub((await params).club)
  if (!club) notFound()
  const s = club.score
  const reports = reportsData.reports.filter((r) => r.club === club.key)

  return (
    <>
      <nav aria-label="경로" className="mb-3 text-xs text-muted-foreground">
        <Link href="/clubs" className="underline-offset-4 hover:underline">학회 비교</Link> / {club.label}
      </nav>
      <PageHeader
        title={club.label}
        description={`${date(club.first_date)}부터 ${date(club.last_date)}까지 기업 리포트 ${num(club.total_reports)}건. 이 중 2019년 7월 이전 ${num(club.archive_reports)}건은 기록으로만 보여 주고 채점하지 않습니다.`}
        meta={`주가 기준일 ${date(clubsData.as_of)}`}
      />

      <KpiList
        items={[
          { label: "채점한 매수 리포트", value: `${num(s.reports)}건`, detail: `시세 확보 ${num(s.priced)}건` },
          { label: "목표가 도달률", value: pct(s.hit_rate_pct, 1, false), detail: `전체 평균 ${pct(clubsData.all.hit_rate_pct, 1, false)}` },
          { label: "발간 후 수익률 (중앙값)", value: <Signed value={s.median_return_pct} />, detail: `초과수익 중앙값 ${pct(s.median_alpha_pct)}` },
          { label: "1년 수익률 (중앙값)", value: <Signed value={s.median_return_1y_pct} />, detail: `1년이 지난 ${num(s.matured_1y)}건 기준` },
        ]}
      />

      <Section id="wall" title="리포트 한 건, 한 칸" description="이 학회의 2019년 7월 이후 매수 리포트. 파랑은 손실, 빨강은 수익, 금색은 +300% 이상.">
        <VerdictWall club={club.key} clubs={[{ key: club.key, label: club.label }]} />
      </Section>

      <Section title="연도별 성적" description="발간 연도 기준. 최근 연도는 목표가에 닿을 시간이 짧습니다.">
        <div className="rounded-xl border">
          <Table>
            <TableCaption className="sr-only">{club.label} 연도별 성적</TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead scope="col">연도</TableHead>
                <TableHead scope="col" className="text-right">채점 리포트</TableHead>
                <TableHead scope="col" className="text-right">목표가 도달률</TableHead>
                <TableHead scope="col" className="text-right">현재 플러스</TableHead>
                <TableHead scope="col" className="text-right">수익률 중앙값</TableHead>
                <TableHead scope="col" className="text-right">초과수익 중앙값</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {[...club.yearly].reverse().map((y) => (
                <TableRow key={y.year}>
                  <th scope="row" className="p-2 text-left font-medium tabular-nums">{y.year}</th>
                  <TableCell className="text-right tabular-nums">{num(y.reports)}</TableCell>
                  <TableCell className="text-right font-semibold tabular-nums">{pct(y.hit_rate_pct, 1, false)}</TableCell>
                  <TableCell className="text-right tabular-nums">{pct(y.win_rate_pct, 1, false)}</TableCell>
                  <TableCell className="text-right"><Signed value={y.median_return_pct} /></TableCell>
                  <TableCell className="text-right"><Signed value={y.median_alpha_pct} /></TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </Section>

      <Section id="reports" title="리포트">
        <ReportTable {...reportPreview(reports)} clubs={[{ key: club.key, label: club.label }]} caption={`${club.label} 리포트 목록과 발간 후 성적`} onlyClub={club.key} />
      </Section>
    </>
  )
}
