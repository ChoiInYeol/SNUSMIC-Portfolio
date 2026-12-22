import type { Metadata } from "next"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import { cn } from "@workspace/ui/lib/utils"

import { KpiList } from "@/components/kpi"
import { PageHeader } from "@/components/page-header"
import { Section } from "@/components/section"
import { Signed } from "@/components/signed"
import { clubLabel, statsData } from "@/lib/data"
import { date, num, pct } from "@/lib/format"

export const metadata: Metadata = {
  title: "통계",
  description: "발간 뒤 두 배 이상 오른 리포트는 발간 시점에 주가 모양이 달랐는지 비교합니다.",
}

// Thresholds from scripts/build_report_performance.py performance_bucket (24-month peak return).
const TIERS: Record<string, string> = {
  Tenbagger: "텐배거 (+900% 이상)",
  Multibagger: "멀티배거 (+300% 이상)",
  Double: "더블 (+100% 이상)",
  Winner: "위너 (+30% 이상)",
  Positive: "플러스 (0% 이상)",
}
const TIER_SHORT: Record<string, string> = { Tenbagger: "텐배거", Multibagger: "멀티배거", Double: "더블", Winner: "위너", Positive: "플러스", Drawdown: "하락", Wrecked: "급락" }

function value(v: number | null, unit: string) {
  if (v == null) return "–"
  return unit === "배" ? `${v.toFixed(2)}배` : unit === "개" ? `${v.toFixed(0)}개` : `${v.toFixed(1)}${unit}`
}

export default function StatsPage() {
  const s = statsData
  const u = s.universe
  const features = new Map(s.features.map((f) => [f.key, f]))
  const tierTotal = Object.values(u.n_by_tier).reduce((a, b) => a + b, 0)
  const maxCoef = Math.max(...s.logit.coefs.map((c) => Math.abs(c.coef)))
  const candidates = s.candidates.filter((c) => c.score > 0)

  return (
    <>
      <PageHeader
        title="두 배 오른 리포트는 무엇이 달랐나"
        description={`발간 후 24개월 안에 최고가가 두 배 이상이 된 리포트(더블 이상)와 나머지를, 발간 시점의 주가 모양으로 비교합니다. ${u.criteria}.`}
        meta={`주가 기준일 ${date(s.as_of)}`}
      />

      <KpiList
        items={[
          { label: "비교한 리포트", value: `${num(u.n_reports)}건`, detail: "리포트당 첫 목표가 하나" },
          { label: "더블 이상 비율", value: pct(u.base_rate_pct, 1, false), detail: "아래 표의 기준 확률" },
          { label: "텐배거", value: `${num(u.n_by_tier.Tenbagger ?? 0)}건`, detail: "24개월 안에 10배" },
          { label: "로지스틱 회귀 AUC", value: s.logit.auc_in_sample.toFixed(3), detail: `표본 안 적합, ${num(s.logit.n)}건` },
        ]}
      />

      <Section title="24개월 최고 수익률 분포" description="발간일 종가 대비 이후 24개월 안의 최고가. 손실 구간은 이 표본에서 빠져 있습니다.">
        <ul className="flex flex-col gap-2 rounded-xl border p-4">
          {s.tier_order.map((tier) => {
            const n = u.n_by_tier[tier] ?? 0
            const share = tierTotal ? (n / tierTotal) * 100 : 0
            return (
              <li key={tier} className="grid grid-cols-[9rem_1fr_5rem] items-center gap-3 text-sm sm:grid-cols-[12rem_1fr_6rem]">
                <span>{TIERS[tier] ?? tier}</span>
                <span aria-hidden className="h-2 rounded-full bg-muted">
                  <span className="block h-2 rounded-full bg-primary" style={{ width: `${share}%` }} />
                </span>
                <span className="text-right tabular-nums">{num(n)}건 <span className="text-xs text-muted-foreground">{share.toFixed(0)}%</span></span>
              </li>
            )
          })}
        </ul>
      </Section>

      <Section
        title="요인별 더블 이상 확률"
        description={`각 요인을 값 크기로 세 구간으로 나눠 구간마다 더블 이상이 된 비율을 셉니다. 괄호는 기준 확률 ${pct(u.base_rate_pct, 1, false)} 대비 배수. ${u.coverage_caveat}`}
      >
        <div className="rounded-xl border">
          <Table>
            <TableCaption className="sr-only">요인 구간별 더블 이상 확률</TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead scope="col">요인</TableHead>
                <TableHead scope="col" className="text-right">표본</TableHead>
                <TableHead scope="col" className="text-right">하위 ⅓</TableHead>
                <TableHead scope="col" className="text-right">중위 ⅓</TableHead>
                <TableHead scope="col" className="text-right">상위 ⅓</TableHead>
                <TableHead scope="col" className="text-right">상하위 차이</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {s.features.map((f) => {
                const bins = s.lift[f.key]?.bins ?? []
                return (
                  <TableRow key={f.key}>
                    <th scope="row" className="p-2 text-left font-medium">
                      {f.label}
                      {f.is_top && <span className="ms-1.5 rounded-sm bg-highlight px-1 py-0.5 text-[0.65rem] font-semibold text-highlight-foreground">주요 요인</span>}
                      <span className="block text-[0.7rem] font-normal text-muted-foreground">{f.desc}</span>
                    </th>
                    <TableCell className="text-right tabular-nums">{num(f.n)}</TableCell>
                    {[0, 1, 2].map((i) => {
                      const b = bins[i]
                      return (
                        <TableCell key={i} className={cn("text-right tabular-nums", b && b.lift >= 1.1 && "font-semibold")}>
                          {b ? <>{pct(b.p_pct, 1, false)} <span className="text-muted-foreground">({b.lift.toFixed(2)})</span></> : "–"}
                          {b && b.lo != null && b.hi != null && <span className="block text-[0.7rem] text-muted-foreground">{value(b.lo, f.unit)} ~ {value(b.hi, f.unit)}</span>}
                        </TableCell>
                      )
                    })}
                    <TableCell className="text-right tabular-nums">{f.lift_spread.toFixed(2)}</TableCell>
                  </TableRow>
                )
              })}
            </TableBody>
          </Table>
        </div>
      </Section>

      <div className="mt-12 grid gap-8 lg:grid-cols-2 [&>*]:min-w-0">
        <Section title="요인을 한꺼번에 넣으면" description={s.logit.note} className="mt-0">
          <ul className="flex flex-col gap-1.5 rounded-xl border p-4">
            {s.logit.coefs.map((c) => (
              <li key={c.key} className="grid grid-cols-[10rem_1fr_3.5rem] items-center gap-3 text-sm">
                <span className="truncate" title={c.label}>{c.label}</span>
                <span aria-hidden className="relative h-2">
                  <span className="absolute inset-y-0 left-1/2 w-px bg-border" />
                  <span
                    className={cn("absolute inset-y-0 rounded-full", c.coef >= 0 ? "left-1/2 bg-chart-1" : "right-1/2 bg-chart-2")}
                    style={{ width: `${(Math.abs(c.coef) / maxCoef) * 50}%` }}
                  />
                </span>
                <span className="text-right tabular-nums">{c.coef > 0 ? "+" : ""}{c.coef.toFixed(2)}</span>
              </li>
            ))}
          </ul>
          <p className="mt-2 text-xs text-muted-foreground">오른쪽(+)은 그 요인이 1표준편차 클수록 더블 이상 확률이 높아졌다는 뜻, 왼쪽(-)은 낮아졌다는 뜻입니다.</p>
        </Section>

        <Section title="주요 요인의 기준선" description="구간 분석에서 차이가 가장 컸던 요인과, 그 요인이 가장 좋았던 구간의 경계값." className="mt-0">
          <ol className="flex flex-col divide-y rounded-xl border">
            {s.top_factors.map((f, i) => (
              <li key={f.key} value={i + 1} className="flex items-baseline justify-between gap-3 px-4 py-2.5 text-sm">
                <span><span className="me-2 text-xs text-muted-foreground tabular-nums">{i + 1}</span>{f.label} {f.cond === ">=" ? "≥" : "≤"} <span className="tabular-nums">{value(f.threshold, f.unit)}</span></span>
                <span className="text-xs text-muted-foreground tabular-nums">기준 대비 {f.best_bin_lift.toFixed(2)}배</span>
              </li>
            ))}
          </ol>
        </Section>
      </div>

      <Section
        title="지금 그 모양을 한 종목"
        description={`최근 리포트 ${num(s.candidates.length)}건 중 주요 요인 ${s.top_factors.length}개 가운데 하나 이상을 만족한 ${num(candidates.length)}건. 과거 표본 안의 상관일 뿐 예측이나 추천이 아닙니다.`}
      >
        <div className="rounded-xl border">
          <Table>
            <TableCaption className="sr-only">주요 요인 충족 종목</TableCaption>
            <TableHeader>
              <TableRow>
                <TableHead scope="col">종목</TableHead>
                <TableHead scope="col">학회</TableHead>
                <TableHead scope="col">발간일</TableHead>
                <TableHead scope="col" className="text-right">충족</TableHead>
                <TableHead scope="col">충족 요인</TableHead>
                <TableHead scope="col" className="text-right">제시 상승여력</TableHead>
                <TableHead scope="col" className="text-right">발간 후</TableHead>
                <TableHead scope="col">현재 등급</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {candidates.map((c) => (
                <TableRow key={`${c.market}-${c.ticker}-${c.report_date}`}>
                  <th scope="row" className="p-2 text-left font-medium whitespace-nowrap">{c.name} <span className="text-[0.7rem] font-normal text-muted-foreground">{c.ticker}</span></th>
                  <TableCell className="whitespace-nowrap">{c.schools.map(clubLabel).join(", ")}</TableCell>
                  <TableCell className="whitespace-nowrap tabular-nums">{date(c.report_date)}</TableCell>
                  <TableCell className="text-right font-semibold tabular-nums">{c.score} / {c.checks.length}</TableCell>
                  <TableCell className="min-w-48 text-[0.7rem] text-muted-foreground">
                    {c.checks.filter((k) => k.pass).map((k) => features.get(k.key)?.label ?? k.key).join(", ") || "없음"}
                  </TableCell>
                  <TableCell className="text-right tabular-nums">{pct(c.stated_upside_pct)}</TableCell>
                  <TableCell className="text-right"><Signed value={c.return_since_pct} /></TableCell>
                  <TableCell className="whitespace-nowrap">{TIER_SHORT[c.tier_now] ?? c.tier_now}{c.stale_price && <span className="text-xs text-muted-foreground"> · 시세 지연</span>}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </Section>

      <Section title="여러 학회가 같은 종목을 보면" description={s.consensus.note}>
        <div className="grid gap-6 lg:grid-cols-[2fr_3fr]">
          <div className="min-w-0 rounded-xl border">
            <Table>
              <TableCaption className="sr-only">커버 학회 수별 더블 이상 확률</TableCaption>
              <TableHeader>
                <TableRow>
                  <TableHead scope="col">커버</TableHead>
                  <TableHead scope="col" className="text-right">리포트</TableHead>
                  <TableHead scope="col" className="text-right">더블 이상</TableHead>
                  <TableHead scope="col" className="text-right">최고 중앙값</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {s.consensus.groups.map((g) => (
                  <TableRow key={g.label}>
                    <th scope="row" className="p-2 text-left font-medium">{g.label}</th>
                    <TableCell className="text-right tabular-nums">{num(g.n)}</TableCell>
                    <TableCell className="text-right tabular-nums">{pct(g.success_pct, 1, false)} <span className="text-muted-foreground">({g.lift.toFixed(2)})</span></TableCell>
                    <TableCell className="text-right"><Signed value={g.median_peak_pct} /></TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
          <div className="min-w-0 rounded-xl border">
            <Table>
              <TableCaption className="sr-only">최근 여러 학회가 함께 커버한 리포트</TableCaption>
              <TableHeader>
                <TableRow>
                  <TableHead scope="col">최근 공동 커버</TableHead>
                  <TableHead scope="col">발간일</TableHead>
                  <TableHead scope="col" className="text-right">학회 수</TableHead>
                  <TableHead scope="col" className="text-right">최고</TableHead>
                  <TableHead scope="col" className="text-right">현재</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {s.consensus.episodes.slice(0, 12).map((e) => (
                  <TableRow key={`${e.ticker}-${e.report_date}-${e.school}`}>
                    <th scope="row" className="p-2 text-left font-medium whitespace-nowrap">{e.name} <span className="text-[0.7rem] font-normal text-muted-foreground">{clubLabel(e.school)}</span></th>
                    <TableCell className="whitespace-nowrap tabular-nums">{date(e.report_date)}</TableCell>
                    <TableCell className="text-right tabular-nums">{e.n_schools}</TableCell>
                    <TableCell className="text-right"><Signed value={e.peak_pct} /></TableCell>
                    <TableCell className="text-right"><Signed value={e.latest_pct} /></TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
        </div>
      </Section>
    </>
  )
}
