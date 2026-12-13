import { ExcessPath } from "@/components/charts/excess-path"
import { Histogram } from "@/components/charts/histogram"
import { KpiList } from "@/components/kpi"
import { Section } from "@/components/section"
import { Signed } from "@/components/signed"
import { num, pct } from "@/lib/format"
import type { Stats } from "@/lib/schemas"

type Study = Stats["event_study"]

/** Share of sampled days (after day 0) whose 95% band sits wholly above zero. */
function aboveZeroShare(study: Study, key: string): number {
  const g = study.groups.find((x) => x.key === key)!
  const days = g.lo.slice(1)
  return days.filter((lo) => lo > 0).length / days.length
}

/**
 * "If you had bought every buy report": dashboard-layout pattern. Headline numbers as a dl, then the path
 * after publication (line chart with band, table view) and the one-year distribution (histogram, table view).
 */
export function EventStudySection({ study }: { study: Study }) {
  const y = study.year
  const lost = Math.round((100 - y.beat_pct) / 10)
  const low = study.groups.find((g) => g.key === "low")!
  const high = study.groups.find((g) => g.key === "high")!
  const last = study.days.length - 1

  return (
    <Section
      id="after"
      title="매수 리포트대로 샀다면, 1년 뒤"
      description={`평균은 시장을 이겼지만 리포트 10건 중 ${lost}건은 시장에 졌습니다. 소수의 큰 승리가 평균을 만들었고, 리포트가 제시한 상승여력은 결과를 거의 설명하지 못했습니다.`}
    >
      <KpiList
        items={[
          { label: "1년 뒤 시장을 이긴 리포트", value: pct(y.beat_pct, 1, false), detail: `1년이 지난 ${num(y.n)}건 중` },
          { label: "평균 초과수익", value: <><Signed value={y.mean} />p</>, detail: `95% 구간 ${pct(y.lo)}p ~ ${pct(y.hi)}p${y.lo <= 0 ? ", 0을 포함" : ""}` },
          { label: "중앙값", value: <><Signed value={y.median} />p</>, detail: `왜도 ${num(y.skew, 2)}: 오른쪽 꼬리가 긴 분포` },
          { label: "가장 잘된 10%를 빼면", value: <><Signed value={y.mean_without_top_decile} />p</>, detail: `상위 ${num(Math.max(1, Math.floor(y.n / 10)))}건을 뺀 평균` },
        ]}
      />

      <div className="mt-6 flex flex-col gap-8">
        <div className="flex flex-col gap-2">
          <h3 className="text-sm font-semibold">발간 후 시장 대비 초과수익</h3>
          <ExcessPath study={study} />
        </div>

        <div className="grid gap-8 lg:grid-cols-[3fr_2fr] [&>*]:min-w-0">
          <div className="flex flex-col gap-2">
            <h3 className="text-sm font-semibold">1년 초과수익의 분포</h3>
            <Histogram edges={study.histogram.edges} counts={study.histogram.counts} mean={y.mean} median={y.median} n={y.n} />
          </div>
          <div className="flex flex-col gap-3 text-sm/relaxed">
            <h3 className="text-sm font-semibold">읽는 법</h3>
            <ul className="flex flex-col gap-3">
              <li>
                <span className="font-medium">발간 직후부터 앞선다.</span> 첫 주 평균 <Signed value={study.week.mean} />p
                (95% 구간 {pct(study.week.lo)} ~ {pct(study.week.hi)}p). 1년 동안 구간이 0 위에 있던 날이 {pct(aboveZeroShare(study, "all") * 100, 0, false)}입니다.
              </li>
              <li>
                <span className="font-medium">상승여력은 예측력이 약하다.</span> 상승여력과 1년 초과수익의 순위상관 ρ = {num(study.upside_rank.rho, 2)}
                (p = {num(study.upside_rank.p, 2)}, {num(study.upside_rank.n)}건). 하위 ⅓({pct(low.range?.[0] ?? 0, 0, false)}~{pct(low.range?.[1] ?? 0, 0, false)})은 1년 <Signed value={low.mean[last]} />p,
                상위 ⅓({pct(high.range?.[0] ?? 0, 0, false)} 이상)은 <Signed value={high.mean[last]} />p였고, 상위 ⅓의 구간은 1년 내내 0을 벗어나지 못했습니다.
              </li>
              <li>
                <span className="font-medium">평균과 중앙값이 갈린다.</span> 평균 <Signed value={y.mean} />p, 중앙값 <Signed value={y.median} />p.
                전형적인 리포트는 시장에 지고, 몇 건의 대박이 평균을 플러스로 올립니다.
              </li>
            </ul>
            <p className="text-xs/relaxed text-muted-foreground">
              초과수익은 매수 후 보유 기준으로, 각 리포트의 시장 지수(코스피, 코스닥, S&P 500) 대비입니다. 0일은 발간일 다음 첫 종가,
              상장폐지 종목은 마지막 종가를 유지합니다. 구간은 같은 종목의 리포트를 한 묶음으로 다시 뽑는 부트스트랩(2,000회)입니다.
              국내 주가와 지수는 배당 제외, 미국 주가는 배당 포함이라 미국 초과수익이 약간 높게 나옵니다. 사후 분석이며 전략 신호에 쓰지 않습니다.
            </p>
          </div>
        </div>
      </div>
    </Section>
  )
}
