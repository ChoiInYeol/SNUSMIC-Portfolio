import { TimeChart } from "@/components/charts/time-chart"

/** How far the index stands from its moving average: red above the line, blue below. */
export function GapChart({ name, dates, gap }: { name: string; dates: string[]; gap: number[] }) {
  return <TimeChart label={`${name}의 200일선 대비 차이`} dates={dates} format="pct" className="h-36 sm:h-36" tools={false} series={[{ key: "gap", label: "200일선 대비", color: "--up", values: gap, base: 0 }]} />
}
