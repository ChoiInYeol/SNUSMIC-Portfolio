import type { Metadata } from "next"
import Link from "next/link"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import { cn } from "@workspace/ui/lib/utils"

import { PageHeader } from "@/components/page-header"
import { Section } from "@/components/section"
import { Signed } from "@/components/signed"
import { reportsData, statsData } from "@/lib/data"
import { date, num, pct } from "@/lib/format"

export const metadata: Metadata = {
  title: "2배 상승 종목 분석",
  description: "발간 후 24개월 안에 2배 이상 오른 리포트의 발간 시점 특징.",
}

// Bands from scripts/build_report_performance.py performance_bucket (24-month peak return).
const TIERS: Record<string, string> = {
  Tenbagger: "900% 이상", Multibagger: "300~900%", Double: "100~300%", Winner: "30~100%", Positive: "0~30%",
}

function value(v: number | null, unit: string) {
  if (v == null) return "–"
  return `${v.toFixed(unit === "배" ? 2 : 1)}${unit}`
}

export default function StatsPage() {
  const { universe: u, features, lift, consensus, tier_order } = statsData
  const tierTotal = Object.values(u.n_by_tier).reduce((a, b) => a + b, 0)

  return (
    <>
      <nav aria-label="경로" className="mb-3 text-xs text-muted-foreground">
        <Link href="/clubs" className="tap-area underline-offset-4 hover:underline">학회</Link> / 2배 상승 종목 분석
      </nav>
      <PageHeader
        title="2배 상승 종목 분석"
        description={`2019년 7월 이후 리포트 ${num(u.n_reports)}건 중 ${pct(u.base_rate_pct, 1, false)}가 24개월 안에 2배 이상 올랐습니다. 학회별 종목당 첫 리포트만 셌습니다.`}
        meta={`${date(reportsData.as_of)} 종가 기준`}
      />

      <Section title="24개월 최고 수익률 분포" className="mt-0">
        <ul className="flex flex-col gap-2 rounded-xl border p-4">
          {tier_order.map((tier) => {
            const n = u.n_by_tier[tier] ?? 0
            const share = tierTotal ? (n / tierTotal) * 100 : 0
            return (
              <li key={tier} className="grid grid-cols-[5rem_1fr_6rem] items-center gap-3 text-sm">
                <span className="tabular-nums">{TIERS[tier] ?? tier}</span>
                <span aria-hidden className="h-2 rounded-full bg-muted">
                  <span className="block h-2 rounded-full bg-primary" style={{ width: `${share}%` }} />
                </span>
                <span className="text-right tabular-nums">{num(n)}건 <span className="text-xs text-muted-foreground">{share.toFixed(0)}%</span></span>
              </li>
            )
          })}
        </ul>
      </Section>

      <Section title="요인별 2배 상승 비율" description="발간 시점의 값이 낮은 순으로 세 구간으로 나눴습니다. 과거 표본의 상관관계이며 예측이 아닙니다.">
        <div className="rounded-xl border">
          <Table>
            <TableCaption className="sr-only">요인 구간별 2배 상승 비율, 구간 차이가 큰 순</TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead scope="col">요인</TableHead>
                <TableHead scope="col" className="text-right">하위 ⅓</TableHead>
                <TableHead scope="col" className="text-right">중위 ⅓</TableHead>
                <TableHead scope="col" className="text-right">상위 ⅓</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {features.map((f) => (
                <TableRow key={f.key}>
                  <th scope="row" className="p-2 text-left font-medium break-keep">
                    {f.label}
                    {f.desc && <span className="block text-[0.7rem] font-normal text-muted-foreground">{f.desc}</span>}
                  </th>
                  {(lift[f.key]?.bins ?? []).map((b) => (
                    <TableCell key={b.label} className={cn("text-right tabular-nums", b.lift >= 1.1 && "font-semibold")}>
                      {pct(b.p_pct, 1, false)}
                      <span className="hidden text-[0.7rem] font-normal text-muted-foreground sm:block">{value(b.lo, f.unit)} ~ {value(b.hi, f.unit)}</span>
                    </TableCell>
                  ))}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </Section>

      <Section title="커버 학회 수별 2배 상승 비율" description={`발간일까지 ${consensus.window_days}일 동안 같은 종목을 다룬 학회 수입니다.`}>
        <div className="max-w-2xl rounded-xl border">
          <Table>
            <TableCaption className="sr-only">커버 학회 수별 2배 상승 비율</TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead scope="col">학회 수</TableHead>
                <TableHead scope="col" className="text-right">리포트</TableHead>
                <TableHead scope="col" className="text-right">2배 상승 비율</TableHead>
                <TableHead scope="col" className="text-right">24개월 최고 중앙값</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {consensus.groups.map((g) => (
                <TableRow key={g.label}>
                  <th scope="row" className="p-2 text-left font-medium">{g.label}</th>
                  <TableCell className="text-right tabular-nums">{num(g.n)}</TableCell>
                  <TableCell className="text-right font-semibold tabular-nums">{pct(g.success_pct, 1, false)}</TableCell>
                  <TableCell className="text-right"><Signed value={g.median_peak_pct} /></TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </Section>
    </>
  )
}
