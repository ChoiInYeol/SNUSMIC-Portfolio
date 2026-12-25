import type { TimeSeries } from "@/components/charts/time-chart"

export type Line = { key: string; name: string; kind: "strategy" | "index" }
export type DailyLine = Line & { values: number[] }

/** The strategy has the colour and the KOSPI, which it has to beat, the plain ink. The other indices share a quiet one and are told apart by their dashes. */
const DASHES: Record<string, TimeSeries["dash"]> = { KOSPI200: "long", NASDAQ100: "dotted", US_TOP10: "dashed", KR_TOP10: "sparse" }
export const lookOf = ({ key, kind }: Pick<Line, "key" | "kind">): Pick<TimeSeries, "color" | "dash"> =>
  kind === "strategy" ? { color: "--chart-1" } : key === "KOSPI" ? { color: "--foreground" } : { color: "--muted-foreground", dash: DASHES[key] }
