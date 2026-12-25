import { TimeChart } from "@/components/charts/time-chart"
import type { TrendIndex } from "@/lib/schemas"

/** What 1 grew into, on a log scale: equal heights are equal ratios. Months in shares are shaded. */
export function GrowthChart({ name, dates, on, curves }: { name: string; dates: string[]; on: number[]; curves: TrendIndex["test"]["curves"] }) {
  return (
    <TimeChart
      label={`${name}: 처음에 넣은 돈이 몇 배가 됐는지`} dates={dates} format="times" scale="log" shade={{ on, label: "주식을 보유한 기간" }}
      series={[
        { key: "rule", label: "이 방법", color: "--chart-1", width: 3, values: curves.rule },
        { key: "index", label: name, color: "--muted-foreground", values: curves.index },
        { key: "parked", label: "올웨더", color: "--muted-foreground", dash: "dashed", width: 1, values: curves.parked },
      ]}
    />
  )
}
