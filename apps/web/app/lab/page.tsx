import type { Metadata } from "next"

import { OverfitChecks } from "@/components/lab/overfit-checks"
import { RuleMatrix, type RuleMarket } from "@/components/lab/rule-matrix"
import { PageHeader } from "@/components/page-header"
import { Section } from "@/components/section"
import { StrategyNav } from "@/components/strategy/strategy-nav"
import { labData, overfitData } from "@/lib/data"
import { date, num, pct } from "@/lib/format"

export const metadata: Metadata = {
  title: "실험",
  description: "종목 교체, 신고가 돌파, RS 상위 규칙의 백테스트와 과최적화 검사.",
}

const MARKETS = [
  { key: "REPORTS", name: "학회 리포트", index: "코스피" },
  { key: "KOSPI200", name: "코스피 200", index: "코스피 200" },
  { key: "KOSDAQ150", name: "코스닥 150", index: "코스닥 150" },
  { key: "US", name: "미국 대형주", index: "SPY", warning: "생존 편향" },
] as const
// The backtest's own labels (verdict/market/backtest.py PILES, MARGINS): one slot per share, swapped for one 25% stronger.
const EVEN = "한 종목 한 칸"
const KEEP = "교체 안 함"
const SWAP = "25% 강하면"

export default function LabPage() {
  const { slots, rules, costs, reports, as_of } = labData
  const markets: RuleMarket[] = MARKETS.map((m) => ({ ...m, result: slots[m.key].index, tried: slots[m.key].tried, beat: slots[m.key].beat_index }))
  const way = (margin: string) => MARKETS.map((m) => slots[m.key].rows.find((r) => r.pile === EVEN && r.margin === margin))
  const monthly = (key: string) => MARKETS.map((m) => (m.key === "REPORTS" ? undefined : rules[m.key].rows.find((r) => r.key === key)))
  // Below the index in every market is retired; holding every share equally stays as the yardstick.
  const all = rules.US.rows.filter((r) => r.key !== "index")
  const kept = all.filter((r) => r.key === "equal" || monthly(r.key).some((result, i) => result && result.cagr_pct > markets[i]!.result.cagr_pct))
  const retired = all.filter((r) => !kept.includes(r)).map((r) => r.name)
  const clean = overfitData.rules.filter((r) => Object.values(r.passed).every(Boolean)).length

  return (
    <>
      <StrategyNav current="/lab" />
      <PageHeader
        title="실험"
        description={`규칙 ${overfitData.rules.length}개 중 과최적화 검사를 모두 통과한 것은 ${clean ? `${clean}개입니다` : "없습니다"}. 참고용 결과입니다.`}
        meta={`${date(as_of)} 종가 기준 백테스트`}
      />

      <Section id="rules" className="mt-0" title="규칙별 성과" description="칸의 숫자는 위부터 지수 대비 연 초과수익, CAGR, MDD입니다. 국내는 당시 지수 구성종목에서 고릅니다.">
        <RuleMatrix
          caption="규칙과 시장별 연 초과수익, CAGR, MDD" markets={markets}
          groups={[
            { name: "종목 교체", note: "추세 조건과 RS 70 이상을 충족한 종목을 최대 10개, 동일 비중으로 보유합니다.", rows: [
              { name: "25% 더 강한 종목으로 교체", note: "매수가 -8% 또는 50일선 이탈 시 매도", results: way(SWAP) },
              { name: "교체 없이 보유", note: "매도 조건은 같음", results: way(KEEP) },
              { name: "신고가 돌파 매수", note: "거래량 1.5배로 50일 신고가 돌파 시 매수, -7% 손절", results: MARKETS.map((m) => slots[m.key].breakout) },
            ] },
            { name: "월간 RS", note: "매월 말 조건에 맞는 종목을 동일 비중으로 교체합니다.", rows: kept.map((r) => ({ name: r.name, note: r.rule, results: monthly(r.key) })) },
          ]}
        />
        <p className="mt-2 text-xs/relaxed break-keep text-muted-foreground">
          교체 설정은 종목 수, 비중, 교체 기준을 바꾼 조합입니다.{retired.length > 0 && ` 모든 시장에서 지수에 못 미친 ${retired.join(", ")} 규칙은 제외했습니다.`}
        </p>
      </Section>

      <Section id="overfit" title="과최적화 검사" description={`설정 ${num(overfitData.rules.reduce((n, r) => n + r.settings, 0))}가지를 돌려, 성적이 특정 설정에만 의존하는지 확인합니다.`}>
        <OverfitChecks rules={overfitData.rules} pass={overfitData.pass} warnings={{ US: "생존 편향" }} />
      </Section>

      <Section id="notes" title="유의 사항">
        <ul className="flex max-w-3xl list-disc flex-col gap-1 ps-4 text-sm/relaxed break-keep text-muted-foreground">
          <li>국내는 당시 구성종목과 상장폐지된 종목까지 넣어 계산했습니다. 미국은 당시 시가총액 자료가 없어 현재 대형주만으로 계산했고, 실제보다 높은 수치입니다(생존 편향).</li>
          <li>지수에는 분배금 재투자를 반영했고, 월간 RS 전략의 종목 배당과 환율은 제외했습니다. 시작 시점은 학회 리포트가 {slots.REPORTS.start.slice(0, 4)}년, 코스피 200이 {rules.KOSPI200.start.slice(0, 4)}년, 코스닥 150이 {rules.KOSDAQ150.start.slice(0, 4)}년, 미국이 {rules.US.start.slice(0, 4)}년입니다.</li>
          <li>매도 시 거래세 {pct(costs.sell_tax_pct, 2, false)}, 매매 시 수수료와 슬리피지 {pct(costs.friction_pct, 2, false)}를 반영했습니다.</li>
          <li>매수 리포트 {num(reports.n)}건에서 발간 시점의 RS와 1년 초과수익은 {reports.p > 0.05 ? "유의한 관계가 없었습니다" : "유의한 관계가 있었습니다"}(순위상관 {num(reports.rho, 2)}).</li>
          <li>일봉 출처: 네이버 증권, KRX(FinanceData/marcap)</li>
        </ul>
      </Section>
    </>
  )
}
