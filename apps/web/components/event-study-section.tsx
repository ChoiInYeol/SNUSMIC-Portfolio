import { ExcessPath } from "@/components/charts/excess-path"
import { Histogram } from "@/components/charts/histogram"
import { LATER } from "@/components/reports/later"
import { Section } from "@/components/section"
import { Signed } from "@/components/signed"
import type { Stats } from "@/lib/schemas"

/** What a buy report returned against the market over the next year. */
export function EventStudySection({ study }: { study: Stats["event_study"] }) {
  const { year, groups, histogram } = study, last = study.days.length - 1
  const mean = (key: "low" | "high") => <Signed value={groups.find((g) => g.key === key)!.mean[last]} />

  return (
    <Section
      id="after" className={LATER} title="발간 1년 뒤 성과"
      description={`시장을 이긴 리포트는 10건 중 ${Math.round(year.beat_pct / 10)}건입니다.${year.mean > year.median ? " 소수의 급등 종목이 평균을 끌어올립니다." : ""}`}
    >
      <div className="grid gap-x-10 gap-y-8 lg:grid-cols-[3fr_2fr]">
        <ExcessPath study={study} />
        <Histogram edges={histogram.edges} counts={histogram.counts} mean={year.mean} median={year.median} n={year.n} />
      </div>
      <p className="mt-4 max-w-3xl text-xs/relaxed break-keep text-muted-foreground">
        가장 많이 오른 10%를 빼면 평균은 <Signed value={year.mean_without_top_decile} />p입니다. 목표 상승여력이 낮은 ⅓은 평균 {mean("low")}p, 높은 ⅓은 {mean("high")}p였습니다.
        발간 다음 거래일 종가에 사서 보유한 기준이며, 배당은 미국 종목에만 들어 있습니다.
      </p>
    </Section>
  )
}
