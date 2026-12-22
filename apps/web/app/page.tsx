import Link from "next/link"

import { AccountSection } from "@/components/account/account-section"
import { EventStudySection } from "@/components/event-study-section"
import { KpiList } from "@/components/kpi"
import { PageHeader } from "@/components/page-header"
import { ReportTable } from "@/components/report-table"
import { Section } from "@/components/section"
import { Signed } from "@/components/signed"
import { VerdictWall } from "@/components/verdict-wall"
import { bookStrategy, clubsData, reportPreview, reportsData, statsData, strategyData } from "@/lib/data"
import { date, krw, num, pct } from "@/lib/format"

export default function Home() {
  const all = clubsData.all
  const ranked = [...clubsData.clubs].sort((a, b) => (b.score.hit_rate_pct ?? 0) - (a.score.hit_rate_pct ?? 0))
  const book = strategyData.portfolio
  const clubs = clubsData.clubs.map((c) => ({ key: c.key, label: c.label }))
  const account = strategyData.account
  const accountStrategy = account && strategyData.strategies.find((s) => s.key === account.strategy)

  return (
    <>
      <PageHeader
        title="학회 리포트 성적표"
        description={`6개 대학 투자학회가 낸 기업 리포트를 발간일 이후의 실제 주가로 채점합니다. 성적은 2019년 7월 이후의 매수 의견 ${num(all.reports)}건으로 매기고, 그 이전 리포트는 기록으로만 보여 줍니다.`}
        meta={`주가 기준일 ${date(reportsData.as_of)}`}
      />

      <KpiList
        items={[
          { label: "채점한 매수 리포트", value: `${num(all.reports)}건`, detail: `시세 확보 ${num(all.priced)}건` },
          { label: "목표가 도달률", value: pct(all.hit_rate_pct, 1, false), detail: `${num(all.with_target)}건 중 ${num(all.target_hits)}건이 한 번이라도 목표가에 닿음` },
          { label: "발간 후 수익률 (중앙값)", value: <Signed value={all.median_return_pct} />, detail: `현재 플러스인 리포트 ${pct(all.win_rate_pct, 1, false)}` },
          { label: "1년 수익률 (중앙값)", value: <Signed value={all.median_return_1y_pct} />, detail: `1년이 지난 ${num(all.matured_1y)}건 기준` },
        ]}
      />

      {account && accountStrategy && <AccountSection account={account} strategyName={accountStrategy.name} />}

      <Section
        id="wall"
        title="리포트 한 건, 한 칸"
        description="2019년 7월 이후 매수 리포트를 발간 순서대로 놓았습니다. 파랑은 발간 후 손실, 빨강은 수익, 금색은 +300% 이상. 범례와 학회를 눌러 걸러 볼 수 있습니다."
      >
        <VerdictWall clubs={clubs} />
      </Section>

      <EventStudySection study={statsData.event_study} />

      <div className="mt-12 grid gap-8 lg:grid-cols-2 [&>*]:min-w-0">
        <Section
          title="학회별 목표가 도달률"
          description="목표가가 있는 매수 리포트 중 발간 후 한 번이라도 목표가에 닿은 비율."
          action={<Link href="/clubs" className="tap-area text-xs underline-offset-4 hover:underline">학회 비교 보기</Link>}
          className="mt-0"
        >
          <ol className="flex flex-col divide-y rounded-xl border">
            {ranked.map((c, i) => (
              <li key={c.key} value={i + 1} className="flex items-center gap-3 px-4 py-2.5 text-sm">
                <span className="w-4 text-xs text-muted-foreground tabular-nums">{i + 1}</span>
                <Link href={`/clubs/${c.key}`} className="flex-1 font-medium underline-offset-4 hover:underline">{c.label}</Link>
                <span className="hidden w-24 sm:block" aria-hidden>
                  <span className="block h-1.5 rounded-full bg-muted">
                    <span className="block h-1.5 rounded-full bg-primary" style={{ width: `${c.score.hit_rate_pct ?? 0}%` }} />
                  </span>
                </span>
                <span className="w-14 text-right font-semibold tabular-nums">{pct(c.score.hit_rate_pct, 1, false)}</span>
                <span className="w-16 text-right text-xs text-muted-foreground tabular-nums">{num(c.score.reports)}건</span>
              </li>
            ))}
          </ol>
        </Section>

        <Section
          title="모델 포트폴리오"
          description={`리포트 신호를 따르는 ${bookStrategy.name}의 백테스트 장부${book.stale ? `. ${date(book.as_of)} 이후 갱신하지 못해 그날 장부를 보여 줍니다` : ""}.`}
          action={<Link href="/strategy" className="tap-area text-xs underline-offset-4 hover:underline">전략 보기</Link>}
          className="mt-0"
        >
          <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-xl border bg-border text-sm">
            {[
              { label: "평가액", value: krw(book.nav_krw), detail: `${date(book.start)} 시작 ${krw(book.initial_krw)}` },
              { label: "누적 수익률", value: <Signed value={book.return_pct} />, detail: `연복리 ${pct(bookStrategy.full.cagr_pct)}` },
              { label: "보유 종목", value: `${book.slots.open}종목`, detail: `주식 ${pct(book.stocks_weight_pct, 1, false)} · ${book.parking_name} ${pct(book.parked_weight_pct, 1, false)}` },
              { label: "매매 대기", value: `${book.buy_candidates.length + book.positions.filter((p) => p.exit_pending).length}건`, detail: `평가일 ${date(book.as_of)}` },
            ].map((item) => (
              <div key={item.label} className="flex flex-col gap-1 bg-card p-4">
                <dt className="text-xs text-muted-foreground">{item.label}</dt>
                <dd className="text-lg font-semibold tabular-nums">{item.value}</dd>
                <dd className="text-xs text-muted-foreground">{item.detail}</dd>
              </div>
            ))}
          </dl>
        </Section>
      </div>

      <Section id="reports" title="전체 리포트" description="수익률은 발간일 종가 대비 최근 종가. 초과수익은 같은 기간 시장 지수 대비. 24개월 최고는 발간 후 2년 안의 최고가 기준.">
        <ReportTable {...reportPreview(reportsData.reports)} clubs={clubs} caption="학회 리포트 목록과 발간 후 성적" />
      </Section>
    </>
  )
}
