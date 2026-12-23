import type { TimeSeries } from "@/components/charts/time-chart"

export type Line = { key: string; name: string; kind: "strategy" | "index" }
export type DailyLine = Line & { values: number[] }

/** Strategies have a colour each; indices share one quiet ink and are told apart by their dashes. */
const DASHES: Record<string, TimeSeries["dash"]> = { NASDAQ100: undefined, KOSPI200: "long", SP500: "dotted", US_TOP10: "dashed", KR_TOP10: "sparse" }
export function lookOf(line: Line, strategies: string[]): Pick<TimeSeries, "color" | "dash"> {
  return line.kind === "strategy" ? { color: `--chart-${strategies.indexOf(line.key) + 1}` } : { color: "--muted-foreground", dash: DASHES[line.key] }
}

/** The strategy the model book follows first, then the other strategies, then the indices. */
export const inOrder = <L extends Line>(lines: L[], headline: string) =>
  [...lines].sort((a, b) => Number(b.kind === "strategy") - Number(a.kind === "strategy") || Number(b.key === headline) - Number(a.key === headline))
