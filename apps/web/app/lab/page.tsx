import type { Metadata } from "next"
import Link from "next/link"

import { OverfitChecks } from "@/components/lab/overfit-checks"
import { ResultTable } from "@/components/lab/result-table"
import { PageHeader } from "@/components/page-header"
import { Section } from "@/components/section"
import { labData, overfitData } from "@/lib/data"
import { date, num, pct } from "@/lib/format"

export const metadata: Metadata = {
  title: "실험",
  description: "종목 교체, 신고가 돌파, RS 상위 규칙의 백테스트와 과최적화 검사.",
}

const POOLS = [
  { key: "REPORTS", label: "학회 리포트", index: "코스피" },
  { key: "KOSPI200", label: "코스피 200", index: "코스피 200" },
  { key: "KOSDAQ150", label: "코스닥 150", index: "코스닥 150" },
  { key: "US", label: "미국 대형주", index: "SPY" },
] as const
const MARKETS = [
  { key: "KOSPI200", label: "코스피 200", index: "코스피 200" },
  { key: "KOSDAQ150", label: "코스닥 150", index: "코스닥 150" },
  { key: "US", label: "미국 대형주", index: "SPY" },
] as const
// The backtest's own labels (scripts/naver_backtest.py PILES, MARGINS): one slot per share, swapped for one 25% stronger.
const EVEN = "한 종목 한 칸"
const KEEP = "교체 안 함"
const SWAP = "25% 강하면"

export default function LabPage() {
  const { slots, rules, costs, reports, as_of } = labData
  const way = (margin: string) => POOLS.map((p) => slots[p.key].rows.find((r) => r.pile === EVEN && r.margin === margin))
  const monthly = MARKETS.map((m) => ({ ...m, rows: rules[m.key].rows, result: rules[m.key].rows.find((r) => r.key === "index")! }))
  // Below the index everywhere is retired; holding every share equally stays as the yardstick.
  const kept = rules.US.rows.filter((r) => r.key !== "index" && (r.key === "equal"
    || monthly.some((t) => (t.rows.find((x) => x.key === r.key)?.cagr_pct ?? -100) > t.result.cagr_pct)))
  const { pass } = overfitData
  const clean = overfitData.rules.filter((r) => Object.values(r.passed).every(Boolean)).length
  const swapped = way(SWAP), stayed = way(KEEP)
  const better = POOLS.filter((_, i) => (swapped[i]?.cagr_pct ?? 0) > (stayed[i]?.cagr_pct ?? 0)).map((p) => p.label)

  return (
    <>
      <nav aria-label="경로" className="mb-3 text-xs text-muted-foreground">
        <Link href="/strategy" className="tap-area underline-offset-4 hover:underline">전략</Link> / 실험
      </nav>
      <PageHeader
        title="실험"
        description={`규칙 ${overfitData.rules.length}개 중 과최적화 검사를 모두 통과한 것은 ${clean ? `${clean}개입니다` : "없습니다"}. 참고용 결과입니다.`}
        meta={<>{date(as_of)} 종가 기준 백테스트. <Link href="/lab/factory" className="tap-area underline underline-offset-4">알파 팩토리</Link></>}
      />

      <Section
        id="slots"
        className="mt-0"
        title="종목 교체"
        description={`추세 조건과 RS 70 이상을 충족한 종목을 최대 10개, 동일 비중으로 보유합니다. ${better.length ? `더 강한 종목으로 교체했을 때 수익률이 높아진 곳은 ${better.join(", ")}입니다.` : "교체해도 수익률은 높아지지 않았습니다."}`}
      >
        <ResultTable
          caption="종목 교체 규칙별 CAGR과 MDD"
          markets={POOLS.map((p) => ({ label: p.label, index: p.index, result: slots[p.key].index }))}
          rows={[
            { name: "25% 더 강한 종목으로 교체", note: "매수가 -8% 또는 50일선 이탈 시 매도", results: swapped },
            { name: "교체 없이 보유", note: "매도 조건은 같음", results: stayed },
            { name: "신고가 돌파 매수", note: "거래량 1.5배로 50일 신고가 돌파 시 매수, -7% 손절", results: POOLS.map((p) => slots[p.key].breakout) },
          ]}
        />
        <p className="mt-2 text-xs text-muted-foreground">
          큰 숫자는 CAGR, 작은 숫자는 MDD, 붉은 칸은 지수 상회. 슬롯 수와 비중 방식까지 바꾼 조합 중 지수를 넘은 것은 {POOLS.map((p) => `${p.label} ${slots[p.key].tried}개 중 ${slots[p.key].beat_index}개`).join(", ")}입니다.
        </p>
      </Section>

      <Section id="rules" title="월간 RS 전략" description="매월 말 조건에 맞는 종목을 동일 비중으로 교체합니다. 국내는 당시 지수 구성종목에서 고릅니다.">
        <ResultTable
          caption="월간 RS 규칙별 CAGR과 MDD"
          markets={monthly}
          rows={kept.map((r) => ({ name: r.name, note: r.rule, results: monthly.map((t) => t.rows.find((x) => x.key === r.key)) }))}
        />
      </Section>

      <Section
        id="overfit"
        title="과최적화 검사"
        description={`설정값 ${num(overfitData.rules.reduce((n, r) => n + r.settings, 0))}가지를 돌려, 성적이 특정 설정에만 의존하는지 봤습니다.`}
      >
        <OverfitChecks rules={overfitData.rules} />
        <dl className="mt-3 grid gap-x-8 gap-y-1.5 text-xs/relaxed break-keep sm:grid-cols-2 [&_dd]:inline [&_dd]:text-muted-foreground [&_dt]:me-1.5 [&_dt]:inline [&_dt]:font-medium">
          <div><dt>인접 설정</dt><dd>설정을 한 단계씩 바꿔도 {num(pass.neighbours)}% 이상 지수를 넘으면 통과</dd></div>
          <div><dt>기간 분할</dt><dd>절반에서 1위인 설정이 나머지 절반에서 중간 이하인 비율. {num(pass.pbo)}% 미만이면 통과</dd></div>
          <div><dt>연도별 검증</dt><dd>직전 해까지의 성적으로 고른 설정의 다음 해 CAGR. 지수보다 높으면 통과</dd></div>
          <div><dt>통계적 유의성</dt><dd>지수 대비 연 수익률 차이의 95% 신뢰구간. 전부 0보다 크면 통과</dd></div>
        </dl>
      </Section>

      <Section id="notes" title="유의 사항">
        <ul className="flex max-w-3xl list-disc flex-col gap-1 ps-4 text-sm/relaxed break-keep text-muted-foreground">
          <li>국내는 당시 구성종목과 상장폐지된 종목까지 넣어 계산했습니다. 미국은 당시 시가총액 자료가 없어 현재 대형주만으로 계산했고, 실제보다 높은 수치입니다(생존 편향).</li>
          <li>지수에는 분배금 재투자를 반영했고, 월간 RS 전략의 종목 배당과 환율은 제외했습니다. 시작 시점은 코스피 200이 {rules.KOSPI200.start.slice(0, 4)}년, 코스닥 150이 {rules.KOSDAQ150.start.slice(0, 4)}년, 미국이 {rules.US.start.slice(0, 4)}년입니다.</li>
          <li>매도 시 거래세 {pct(costs.sell_tax_pct, 2, false)}, 매매 시 수수료와 슬리피지 {pct(costs.friction_pct, 2, false)}를 반영했습니다.</li>
          <li>매수 리포트 {num(reports.n)}건에서 발간 시점의 RS와 1년 초과수익은 {reports.p > 0.05 ? "유의한 관계가 없었습니다" : "유의한 관계가 있었습니다"}(순위상관 {num(reports.rho, 2)}).</li>
          <li>일봉 출처: 네이버 증권, KRX(FinanceData/marcap)</li>
        </ul>
      </Section>
    </>
  )
}
