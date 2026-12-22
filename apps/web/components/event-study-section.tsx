import { ExcessPath } from "@/components/charts/excess-path"
import { Histogram } from "@/components/charts/histogram"
import { KpiList } from "@/components/kpi"
import { Section } from "@/components/section"
import { Signed } from "@/components/signed"
import { num, pct } from "@/lib/format"
import type { Stats } from "@/lib/schemas"

type Study = Stats["event_study"]

/** What a buy report returned against the market over the next year. */
export function EventStudySection({ study }: { study: Study }) {
  const y = study.year
  const lost = Math.round((100 - y.beat_pct) / 10)
  const low = study.groups.find((g) => g.key === "low")!
  const high = study.groups.find((g) => g.key === "high")!
  const last = study.days.length - 1

  return (
    <Section
      id="after"
      title="발간 1년 뒤 성과"
      description={`10건 중 ${lost}건은 시장 수익률을 밑돌았습니다.${y.mean > y.median ? " 소수의 급등 종목이 평균을 끌어올립니다." : ""}`}
    >
      <KpiList
        items={[
          { label: "시장 상회 비율", value: pct(y.beat_pct, 1, false), detail: `1년이 지난 ${num(y.n)}건 기준` },
          { label: "평균 초과수익", value: <><Signed value={y.mean} />p</>, detail: `95% 신뢰구간 ${pct(y.lo)}p ~ ${pct(y.hi)}p` },
          { label: "초과수익 중앙값", value: <><Signed value={y.median} />p</> },
          { label: "상위 10% 제외 평균", value: <><Signed value={y.mean_without_top_decile} />p</>, detail: `상위 ${num(Math.max(1, Math.floor(y.n / 10)))}건 제외` },
        ]}
      />

      <div className="mt-6 grid gap-8 lg:grid-cols-[3fr_2fr] [&>*]:min-w-0">
        <div className="flex flex-col gap-2">
          <h3 className="text-sm font-semibold">발간 후 시장 대비 초과수익</h3>
          <ExcessPath study={study} />
        </div>
        <div className="flex flex-col gap-2">
          <h3 className="text-sm font-semibold">1년 초과수익 분포</h3>
          <Histogram edges={study.histogram.edges} counts={study.histogram.counts} mean={y.mean} median={y.median} n={y.n} />
        </div>
      </div>
      <p className="mt-3 max-w-3xl text-xs/relaxed break-keep text-muted-foreground">
        리포트가 제시한 상승여력 상위 ⅓의 1년 초과수익은 <Signed value={high.mean[last]} />p, 하위 ⅓은 <Signed value={low.mean[last]} />p입니다.
        발간 다음 거래일 종가에 매수해 보유한 기준이며, 배당은 미국 종목에만 포함됩니다.
      </p>
    </Section>
  )
}
