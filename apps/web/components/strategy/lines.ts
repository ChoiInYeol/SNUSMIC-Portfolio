import type { TimeSeries } from "@/components/charts/time-chart"

export type Line = { key: string; name: string; kind: "strategy" | "index" }
export type DailyLine = Line & { values: number[] }

/** Each strategy has a colour of its own, and the index it has to beat the plain ink. The other indices share a quiet one. Dashes tell apart what shares a colour. */
const LOOKS: Record<string, Pick<TimeSeries, "color" | "dash">> = {
  top3: { color: "--chart-3" }, dual: { color: "--chart-1" }, KOSPI: { color: "--foreground" }, NASDAQ100: { color: "--foreground", dash: "dashed" },
  SP500: { color: "--muted-foreground" }, KOSPI200: { color: "--muted-foreground", dash: "long" }, US_TOP10: { color: "--muted-foreground", dash: "dotted" }, KR_TOP10: { color: "--muted-foreground", dash: "sparse" },
}
export const lookOf = ({ key }: Pick<Line, "key">) => LOOKS[key]!
