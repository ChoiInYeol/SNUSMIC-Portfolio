import { IconAlertTriangle } from "@tabler/icons-react"
import Link from "next/link"
import { Alert, AlertTitle } from "@workspace/ui/components/alert"

import { PageHeader } from "@/components/page-header"
import { Section } from "@/components/section"
import { Signed } from "@/components/signed"
import { Scoreboard } from "@/components/strategy/scoreboard"
import { DualStatus } from "@/components/today/dual-status"
import { ReportStrategy } from "@/components/today/report-strategy"
import { TrendState } from "@/components/trend/trend-state"
import { clubLabel, clubsData, ideasData, reportsData, trendData } from "@/lib/data"
import { date, num } from "@/lib/format"
import { overdue } from "@/lib/trend"

const RECENT = 6

export default function Home() {
  const recent = [...reportsData.reports].filter((r) => r.date).sort((a, b) => b.date!.localeCompare(a.date!)).slice(0, RECENT)

  return (
    <>
      <PageHeader
        title="오늘의 판단"
        description={`대학 투자학회 ${clubsData.clubs.length}곳의 매수 리포트 ${num(clubsData.all.reports)}건을 따라가는 전략이 지금 무엇을 사고파는지 보여 줍니다.`}
        meta={`${date(ideasData.as_of)} 종가 기준`}
      />

      <Section id="report-strategy" className="mt-0" title="리포트 전략" action={<Link href="/strategy" className="tap-area text-xs underline-offset-4 hover:underline">전략 비교</Link>}>
        <div className="flex flex-col gap-4">
          <DualStatus />
          <ReportStrategy />
        </div>
      </Section>

      <Section id="reports" title="새 리포트" action={<Link href="/reports" className="tap-area text-xs underline-offset-4 hover:underline">리포트 성적표</Link>}>
        <ul className="grid gap-px overflow-hidden rounded-xl border bg-border md:grid-cols-2">
          {recent.map((r) => (
            <li key={r.id} className="flex items-center justify-between gap-3 bg-card px-4 py-2.5 text-sm">
              <span className="flex min-w-0 flex-col">
                <Link href={`/stocks/${r.ticker}`} prefetch={false} className="tap-area truncate font-medium underline-offset-4 hover:underline">{r.name}</Link>
                <span className="text-xs text-muted-foreground tabular-nums">{date(r.date)} {clubLabel(r.club)}</span>
              </span>
              {r.upside_pct != null && <span className="shrink-0 text-xs text-muted-foreground">제시 상승여력 <Signed value={r.upside_pct} className="text-sm font-semibold" /></span>}
            </li>
          ))}
        </ul>
      </Section>

      <Section id="scores" title="전략 성과" description="모두 비용을 뺀 백테스트입니다.">
        <Scoreboard />
      </Section>

      <Section id="trend" title="지수 추세 전략" description="리포트와 별개로, 지수가 200일선 위일 때만 구성종목을 사는 전략입니다. 매월 마지막 거래일에 판단합니다.">
        {trendData.indexes.some((i) => overdue(i, ideasData.as_of)) && (
          <Alert className="mb-4">
            <IconAlertTriangle aria-hidden />
            <AlertTitle>추세 판단일이 지났지만 시장 자료가 갱신되지 않았습니다. {date(trendData.as_of)} 자료입니다.</AlertTitle>
          </Alert>
        )}
        <div className="grid gap-4 md:grid-cols-2">
          {trendData.indexes.map((i) => (
            <TrendState key={i.key} index={i} action={<Link href={i.key === "KOSPI200" ? `/strategy/trend#${i.key}` : `/ideas?list=${i.key}`} className="tap-area font-medium text-foreground underline-offset-4 hover:underline">{i.up ? "RS 상위 종목" : "올웨더"} 보유 중</Link>} />
          ))}
        </div>
      </Section>
    </>
  )
}
