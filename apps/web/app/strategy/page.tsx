import type { Metadata } from "next"
import Link from "next/link"

import { RateBars } from "@/components/charts/rate-bars"
import { OverfitChecks } from "@/components/lab/overfit-checks"
import { PageHeader } from "@/components/page-header"
import { Section } from "@/components/section"
import { Explorer } from "@/components/strategy/explorer"
import { inOrder, lookOf } from "@/components/strategy/lines"
import { Scoreboard } from "@/components/strategy/scoreboard"
import { StrategyNav } from "@/components/strategy/strategy-nav"
import { aheadOf, byYear, leadByStart } from "@/lib/performance"
import { navData, overfitData, strategyData } from "@/lib/data"
import { date, num, pct } from "@/lib/format"
import { fallsFrom, measure } from "@/lib/ranges"

export const metadata: Metadata = {
  title: "전략",
  description: "학회 리포트 전략과 지수를 원하는 시작일부터 비교하는 백테스트.",
}

const SCENARIOS: Record<string, string> = {
  baseline: "기본",
  exclude_top_1: "수익 1위 종목 제외",
  exclude_top_3: "수익 상위 3종목 제외",
  exclude_top_5: "수익 상위 5종목 제외",
  delay_1: "매수 1거래일 지연",
  delay_3: "매수 3거래일 지연",
  delay_5: "매수 5거래일 지연",
}

export default function StrategyPage() {
  const { headline, strategies, robustness, costs } = strategyData, { dates } = navData
  const lines = inOrder(navData.lines, headline), last = dates.length - 1
  const { out_of_sample: { start: unseen } } = strategies[0]!, turn = dates.findIndex((day) => day >= unseen) - 1
  const tested = inOrder(strategies.map((s) => ({ ...s, kind: "strategy" as const })), headline).flatMap((s) => overfitData.rules.find((r) => r.key === s.key) ?? [])
  // The index the checks below measure against is the one the page opens with, so its numbers agree.
  const index = lines.find((l) => l.name === tested[0]?.index) ?? lines.find((l) => l.kind === "index")!, own = lines[0]!
  const cagr = (values: number[], from: number, to: number) => measure(dates, values, from, to)?.cagr ?? 0
  const whole = Object.fromEntries(lines.map((l) => [l.key, { ...measure(dates, l.values, 0, last)!, now: fallsFrom(l.values, 0).at(-1)! }]))
  const names = [...new Set(dates.map((day) => day.slice(0, 4)))]
  const years = lines.map(({ values, ...line }) => {
    const each = byYear(dates, values)
    return { ...line, years: names.map((year) => each[year]!), seen: cagr(values, 0, turn), unseen: cagr(values, turn, last), whole: whole[line.key]!.cagr!, mdd: whole[line.key]!.mdd }
  })

  return (
    <>
      <StrategyNav current="/strategy" />
      <PageHeader
        title="전략"
        description="학회 매수 리포트로 운용하는 전략과 지수를 원하는 날부터 비교합니다. 비용을 뺀 백테스트이며 모두 원화 기준입니다."
        meta={<>{date(navData.as_of)} 종가 기준. <Link href="/portfolio" className="tap-area underline underline-offset-4">모델 포트폴리오</Link>는 {own.name} 전략을 따릅니다.</>}
      />

      <section id="top" aria-label="전략과 지수의 성과" className="scroll-mt-16">
        <Explorer
          lines={lines.map(({ key, name, kind }) => ({ key, name, kind }))} whole={whole} span={[dates[0]!, dates[last]!]}
          opening={{ strategy: own.key, index: index.key, unseen, ahead: aheadOf(leadByStart(dates, own.values, index.values)) }}
          years={{ names, rows: years, split: { seen: `${names[0]}~${dates[turn]!.slice(0, 4)}`, unseen: `${unseen.slice(0, 4)}~` } }}
        />
      </section>

      <Section id="robustness" title="검증" description={`종목, 매수일, 설정이 달랐어도 결과가 비슷했을지 확인합니다. 수익 상위 5종목이 전체 이익의 ${pct(robustness.top5_positive_pnl_share_pct, 0, false)}를 차지합니다.`}>
        <div className="flex flex-col gap-8">
          <RateBars
            title="종목과 매수일을 바꾼 결과" caption="조건을 바꾼 전략의 CAGR과 MDD" head="조건"
            rows={robustness.scenarios.map((s, i, all) => ({ key: s.id, name: SCENARIOS[s.id] ?? s.id, cagr: s.cagr_pct, mdd: s.mdd_pct, strong: s.kind === "baseline", apart: i > 0 && s.kind !== all[i - 1]!.kind }))}
            lines={lines.filter((l) => l.key === index.key || l.key === "KOSPI200").map((l) => ({ ...lookOf(l, []), key: l.key, name: l.name, cagr: whole[l.key]!.cagr! }))}
          />
          <div>
            <div className="mb-3 flex items-baseline justify-between gap-3"><h3 className="text-sm font-semibold">과최적화 검사</h3><Link href="/lab#overfit" className="tap-area text-xs underline underline-offset-4">다른 규칙의 결과</Link></div>
            <OverfitChecks rules={tested} pass={overfitData.pass} />
          </div>
        </div>
      </Section>

      <Section id="scores" title="전체 전략 비교" description="사이트에서 추천하는 모든 전략을 각자의 지수와 비교합니다.">
        <Scoreboard />
      </Section>

      <Section id="method" title="규칙과 비용">
        <dl className="grid max-w-4xl gap-x-8 gap-y-3 text-sm/relaxed break-keep sm:grid-cols-[12rem_1fr] [&_dd]:text-muted-foreground [&_dt]:font-medium">
          {inOrder(strategies.map((s) => ({ ...s, kind: "strategy" as const })), headline).map((s) => <div key={s.key} className="contents"><dt>{s.name}</dt><dd className="max-sm:-mt-2">{s.rule} 거래 {num(s.full.trades)}회, 승률 {pct(s.full.win_rate_pct, 0, false)}, 평균 보유 {num(s.full.avg_hold_days)}일입니다.</dd></div>)}
          <dt>적립식</dt><dd className="max-sm:-mt-2">1,000만원으로 시작해 매월 첫 거래일에 100만원을 넣고, 2년마다 월 납입액을 100만원씩 늘립니다.</dd>
          <dt>지수</dt><dd className="max-sm:-mt-2">배당을 재투자한 QQQ, SPY, KODEX 200입니다. 시총 상위 10은 매월 말 시가총액 상위 10종목을 같은 비중으로 보유합니다.</dd>
          <dt>비용</dt><dd className="max-sm:-mt-2">매도 거래세 {pct(costs.sell_tax_pct, 2, false)}, 매매 수수료와 슬리피지 {pct(costs.friction_pct, 2, false)}. 현금 이자는 연 {num(costs.cash_yield_pct)}%입니다.</dd>
          <dt>표본 외</dt><dd className="max-sm:-mt-2">{date(unseen)}부터의 성적입니다. 연구하면서 이미 확인한 값이라 새로운 시험은 아닙니다.</dd>
        </dl>
      </Section>
    </>
  )
}
