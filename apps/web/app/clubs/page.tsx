import type { Metadata } from "next"
import Link from "next/link"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"

import { PageHeader } from "@/components/page-header"
import { Section } from "@/components/section"
import { Signed } from "@/components/signed"
import { clubsData } from "@/lib/data"
import { date, num, pct } from "@/lib/format"

export const metadata: Metadata = {
  title: "학회 비교",
  description: "대학 투자학회 여섯 곳의 매수 리포트를 같은 기준으로 채점해 목표가 도달률과 수익률을 비교합니다.",
}

export default function ClubsPage() {
  const clubs = [...clubsData.clubs].sort((a, b) => b.score.reports - a.score.reports)
  const years = [...new Set(clubs.flatMap((c) => c.yearly.map((y) => y.year)))].sort()

  return (
    <>
      <PageHeader
        title="학회 비교"
        description="같은 기준으로 여섯 학회를 나란히 봅니다. 2019년 7월 이후 매수 의견만 채점하고, 리포트가 적은 학회와 최근 리포트가 많은 해는 숫자가 크게 흔들릴 수 있습니다."
        meta={`주가 기준일 ${date(clubsData.as_of)}`}
      />

      <Section title="학회별 성적" description="도달률은 목표가가 있는 리포트 기준. 초과수익은 같은 기간 시장 지수 대비.">
        <div className="rounded-xl border">
          <Table>
            <TableCaption className="sr-only">학회별 매수 리포트 성적 비교</TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead scope="col">학회</TableHead>
                <TableHead scope="col" className="text-right">채점 리포트</TableHead>
                <TableHead scope="col" className="text-right">목표가 도달률</TableHead>
                <TableHead scope="col" className="text-right">현재 플러스</TableHead>
                <TableHead scope="col" className="text-right">수익률 중앙값</TableHead>
                <TableHead scope="col" className="text-right">초과수익 중앙값</TableHead>
                <TableHead scope="col" className="text-right">1년 수익률 중앙값</TableHead>
                <TableHead scope="col">첫 리포트</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {clubs.map((c) => (
                <TableRow key={c.key}>
                  <th scope="row" className="p-2 text-left font-medium whitespace-nowrap">
                    <Link href={`/clubs/${c.key}`} className="underline-offset-4 hover:underline">{c.label}</Link>
                  </th>
                  <TableCell className="text-right tabular-nums">{num(c.score.reports)}</TableCell>
                  <TableCell className="text-right font-semibold tabular-nums">{pct(c.score.hit_rate_pct, 1, false)}</TableCell>
                  <TableCell className="text-right tabular-nums">{pct(c.score.win_rate_pct, 1, false)}</TableCell>
                  <TableCell className="text-right"><Signed value={c.score.median_return_pct} /></TableCell>
                  <TableCell className="text-right"><Signed value={c.score.median_alpha_pct} /></TableCell>
                  <TableCell className="text-right"><Signed value={c.score.median_return_1y_pct} /></TableCell>
                  <TableCell className="whitespace-nowrap tabular-nums">{date(c.first_date)}</TableCell>
                </TableRow>
              ))}
              <TableRow className="bg-muted/40">
                <th scope="row" className="p-2 text-left font-medium">전체</th>
                <TableCell className="text-right tabular-nums">{num(clubsData.all.reports)}</TableCell>
                <TableCell className="text-right font-semibold tabular-nums">{pct(clubsData.all.hit_rate_pct, 1, false)}</TableCell>
                <TableCell className="text-right tabular-nums">{pct(clubsData.all.win_rate_pct, 1, false)}</TableCell>
                <TableCell className="text-right"><Signed value={clubsData.all.median_return_pct} /></TableCell>
                <TableCell className="text-right"><Signed value={clubsData.all.median_alpha_pct} /></TableCell>
                <TableCell className="text-right"><Signed value={clubsData.all.median_return_1y_pct} /></TableCell>
                <TableCell />
              </TableRow>
            </TableBody>
          </Table>
        </div>
      </Section>

      <Section title="연도별 목표가 도달률" description="발간 연도 기준. 괄호 안은 그해 채점한 리포트 수. 최근 연도는 아직 목표가에 닿을 시간이 짧습니다.">
        <div className="rounded-xl border">
          <Table>
            <TableCaption className="sr-only">학회와 발간 연도별 목표가 도달률</TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead scope="col">학회</TableHead>
                {years.map((y) => <TableHead key={y} scope="col" className="text-right tabular-nums">{y}</TableHead>)}
              </TableRow>
            </TableHeader>
            <TableBody>
              {clubs.map((c) => {
                const byYear = new Map(c.yearly.map((y) => [y.year, y]))
                return (
                  <TableRow key={c.key}>
                    <th scope="row" className="p-2 text-left font-medium whitespace-nowrap">{c.label}</th>
                    {years.map((y) => {
                      const s = byYear.get(y)
                      return (
                        <TableCell key={y} className="text-right whitespace-nowrap tabular-nums">
                          {s && s.reports > 0 ? <>{pct(s.hit_rate_pct, 0, false)} <span className="text-muted-foreground">({s.reports})</span></> : <span className="text-muted-foreground">–</span>}
                        </TableCell>
                      )
                    })}
                  </TableRow>
                )
              })}
            </TableBody>
          </Table>
        </div>
      </Section>
    </>
  )
}
