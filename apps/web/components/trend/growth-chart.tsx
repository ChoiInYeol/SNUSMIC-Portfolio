import { TimeChart } from "@/components/charts/time-chart"
import type { TrendIndex } from "@/lib/schemas"

const SERIES = [
  { key: "rule", label: "전략", color: "--chart-1", width: 3 },
  { key: "index", label: "지수", color: "--muted-foreground" },
  { key: "parked", label: "올웨더", color: "--muted-foreground", dash: "dashed", width: 1 },
] as const

/** What 1 grew into, on a log scale: equal heights are equal ratios. Months in shares are shaded. */
export function GrowthChart({ name, dates, on, curves }: { name: string; dates: string[]; on: number[]; curves: TrendIndex["test"]["curves"] }) {
  return (
    <TimeChart
      label={`${name}: 1을 투자했을 때의 가치, 로그 눈금`} dates={dates} format="times" scale="log" shade={{ on, label: "주식 보유 기간" }}
      series={SERIES.map((s) => ({ ...s, values: curves[s.key] }))}
    />
  )
}
