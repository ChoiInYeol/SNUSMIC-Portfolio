import type { Metadata } from "next"

import { OverfitChecks } from "@/components/lab/overfit-checks"
import { RuleMatrix, type RuleMarket } from "@/components/lab/rule-matrix"
import { PageHeader } from "@/components/page-header"
import { Section } from "@/components/section"
import { SectionNav } from "@/components/section-nav"
import { labData, overfitData } from "@/lib/data"
import { date, num, pct } from "@/lib/format"

export const metadata: Metadata = {
  title: "매매법 비교",
  description: "신고가 돌파, 눌림목처럼 널리 알려진 매매법이 지수보다 나았는지 과거 시세로 계산한 결과.",
}

const TOO_GOOD = "실제보다 높게 나옴" // American shares are those that are large today
const MARKETS = [
  { key: "REPORTS", name: "학회 리포트", index: "코스피" },
  { key: "KOSPI200", name: "코스피 200", index: "코스피 200" },
  { key: "KOSDAQ150", name: "코스닥 150", index: "코스닥 150" },
  { key: "US", name: "미국 대형주", index: "S&P 500", warning: TOO_GOOD },
] as const
// The backtest's own labels (verdict/market/rotation.py PILES, MARGINS): one slot per share, swapped for one 25% stronger.
const EVEN = "한 종목 한 칸"
const KEEP = "교체 안 함"
const SWAP = "25% 강하면"

export default function LabPage() {
  const { slots, rules, costs, reports, as_of } = labData
  const markets: RuleMarket[] = MARKETS.map((m) => ({ ...m, result: slots[m.key].index, since: slots[m.key].start.slice(0, 4) }))
  const way = (margin: string) => MARKETS.map((m) => slots[m.key].rows.find((r) => r.pile === EVEN && r.margin === margin))
  const monthly = (key: string) => MARKETS.map((m) => (m.key === "REPORTS" ? undefined : rules[m.key].rows.find((r) => r.key === key)))
  // Below the index in every market is retired; holding every share equally stays as the yardstick.
  const all = rules.US.rows.filter((r) => r.key !== "index")
  const kept = all.filter((r) => r.key === "equal" || monthly(r.key).some((result, i) => result && result.cagr_pct > markets[i]!.result.cagr_pct))
  const retired = all.filter((r) => !kept.includes(r)).map((r) => r.name)
  const clean = overfitData.rules.filter((r) => Object.values(r.passed).every(Boolean)).length

  return (
    <>
      <SectionNav current="/lab" />
      <PageHeader
        title="매매법 비교"
        description={`신고가 돌파, 눌림목처럼 널리 알려진 매매법이 지수보다 나았는지 과거 시세로 계산했습니다. 수익률이 지수보다 높았던 것도 있지만, ${clean ? `아래 검사를 모두 통과한 것은 ${clean}가지입니다` : "앞으로도 그럴 것이라고 볼 만한 매매법은 찾지 못했습니다"}.`}
        meta={`${date(as_of)}까지의 시세로 계산`}
      />

      <Section id="rules" className="mt-0" title="매매법별 수익률" description="같은 매매법을 대학 투자학회 리포트에 나온 종목, 코스피 200, 코스닥 150, 미국 대형주에 각각 써 본 결과입니다. 칸마다 맨 위는 지수보다 연 몇 %p 높거나 낮았는지, 그 아래는 연평균 수익률(CAGR)과 최대 낙폭(MDD)입니다.">
        <RuleMatrix
          caption="매매법마다 지수와의 차이, 연평균 수익률, 최대 낙폭" markets={markets}
          groups={[
            { name: "매일 확인하는 매매법", note: "상승 추세이고 RS(시장에서 몇 번째로 강한지, 99가 가장 강함)가 70 이상인 종목을 최대 10개, 같은 금액씩 보유합니다.", rows: [
              { name: "더 강한 종목으로 교체", note: "최근 1년 상승률이 보유 종목의 1.25배를 넘는 종목이 나오면 바꿉니다. 매수가보다 8% 내리거나 50일선 아래로 내려가면 팝니다.", results: way(SWAP) },
              { name: "교체하지 않고 보유", note: "매수가보다 8% 내리거나 50일선 아래로 내려가면 팝니다. 더 강한 종목이 나와도 바꾸지 않습니다.", results: way(KEEP) },
              { name: "신고가 돌파 매수", note: "최근 50일 최고가를 넘고 거래량이 평소의 1.5배 이상인 날 삽니다. 매수가보다 7% 내리거나 50일선 아래로 내려가면 팝니다.", results: MARKETS.map((m) => slots[m.key].breakout) },
            ] },
            { name: "한 달에 한 번 바꾸는 매매법", note: "매월 말 조건에 맞는 종목을 골라 같은 금액씩 보유합니다.", rows: kept.map((r) => ({ name: r.name, note: r.rule, results: monthly(r.key) })) },
          ]}
        />
        <p className="mt-3 text-xs/relaxed text-muted-foreground">
          –는 계산하지 않은 칸입니다.{retired.length > 0 && ` 어디서도 지수보다 높지 않았던 매매법 ${retired.length}가지(${retired.join(", ")})는 뺐습니다.`}
        </p>
      </Section>

      <Section id="overfit" title="믿을 만한 결과인지 검사" description={`'더 강한 종목으로 교체'와 이 사이트의 예전 전략 ${overfitData.rules.length - MARKETS.length}가지가 과거에만 잘 맞는 결과(과최적화)는 아닌지, 종목 수나 손절 기준 같은 조건을 바꿔 ${num(overfitData.rules.reduce((n, r) => n + r.settings, 0))}번 계산해 확인했습니다. 위 표의 나머지 매매법은 검사하지 않았습니다.`}>
        <OverfitChecks rules={overfitData.rules} pass={overfitData.pass} warnings={{ US: TOO_GOOD }} />
      </Section>

      <Section id="notes" title="유의 사항">
        <ul className="flex max-w-3xl list-disc flex-col gap-1 ps-4 text-sm/relaxed text-muted-foreground">
          <li>미국은 지금 남아 있는 큰 회사만 계산에 넣어 실제보다 높게 나왔습니다. 국내는 그때그때의 지수 구성 종목으로 계산했고, 나중에 상장폐지된 종목도 들어 있습니다.</li>
          <li>지수에는 배당이 들어 있지만 종목에는 대부분 없습니다. 그래서 매매법의 수익률은 실제보다 조금 낮게 나왔습니다.</li>
          <li>매매 비용을 뺀 수익률입니다. 팔 때 거래세 {pct(costs.sell_tax_pct, 1, false)}, 사고팔 때마다 수수료 등 {pct(costs.friction_pct, 1, false)}로 계산했습니다.</li>
          <li>학회 리포트 {num(reports.n)}건을 보면, 발간할 때 RS가 높던 종목이 발간 후 1년 동안 {reports.p > 0.05 ? "더 오르지는 않았습니다" : reports.rho > 0 ? "더 올랐습니다" : "덜 올랐습니다"}.</li>
          <li>시세 출처: 네이버 증권, KRX(FinanceData/marcap)</li>
        </ul>
      </Section>
    </>
  )
}
