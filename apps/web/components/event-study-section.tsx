import { ExcessPath } from "@/components/charts/excess-path"
import { Histogram } from "@/components/charts/histogram"
import { LATER } from "@/components/reports/later"
import { Section } from "@/components/section"
import { num } from "@/lib/format"
import type { Stats } from "@/lib/schemas"

/** What a buy report returned against the market over the next year. */
export function EventStudySection({ study }: { study: Stats["event_study"] }) {
  const { year, histogram } = study, rest = year.mean_without_top_decile

  return (
    <Section
      id="after" className={LATER} title="지수와 비교한 1년 뒤 수익률"
      description={`발간 1년 뒤 지수보다 더 오른 리포트는 10건 중 ${Math.round(year.beat_pct / 10)}건이었습니다.${year.mean > year.median ? " 몇몇 급등 종목이 평균을 끌어올렸습니다." : ""} 지수는 코스피, 코스닥, S&P 500 중 그 종목이 속한 시장의 지수입니다.`}
    >
      <div className="grid gap-x-10 gap-y-8 lg:grid-cols-[3fr_2fr]">
        <ExcessPath study={study} />
        <Histogram edges={histogram.edges} counts={histogram.counts} mean={year.mean} median={year.median} n={year.n} />
      </div>
      <p className="mt-4 max-w-3xl text-xs/relaxed text-muted-foreground">
        가장 많이 오른 10%를 빼면 평균은 지수보다 {num(Math.abs(rest), 1)}%p {rest < 0 ? "낮았습니다" : "높았습니다"}. 발간 다음 거래일 종가에 샀다고 계산했습니다. 배당은 미국 종목에만 넣었습니다.
      </p>
    </Section>
  )
}
