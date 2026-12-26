import { krw, num, pct } from "@/lib/format"

export type TimeSeries = {
  key: string
  label: string
  /** A theme token such as "--chart-1". */
  color: string
  values: (number | null)[]
  width?: 1 | 2 | 3
  dash?: keyof typeof DASHES
  /** Filled down to the axis. */
  area?: boolean
  /** Red above this value and blue below it, both filled. */
  base?: number
  /** Another measure on the same days gets a plot of its own below the first: its number from 1, and how it is written. The scale and the statistics stay with the first. */
  pane?: number
  format?: TimeFormat
  /** Lowest and highest value of the axis, for measures with fixed ends such as ranks and shares. */
  range?: [number, number]
}

/** Dash and gap of each pattern, in pixels, for legends and pictures. */
export const DASHES = { dashed: [5, 3], dotted: [1.5, 2.5], long: [9, 3], sparse: [1.5, 5] } as const

const FORMATS = {
  pct: (v: number) => pct(v),
  share: (v: number) => pct(v, 0, false),
  krw: (v: number) => krw(v),
  times: (v: number) => `${v.toFixed(v >= 10 ? 1 : 2)}배`,
  points: (v: number) => num(v, v >= 1000 ? 0 : 1),
  rank: (v: number) => num(v),
} as const
export type TimeFormat = keyof typeof FORMATS
export const formatOf = (format: TimeFormat) => FORMATS[format]

/**
 * `percent` and `growth` start every line anew on the first day in view: at 0%, or at 1 on a scale where equal heights are
 * equal ratios. Growth is for lines so far apart that percent would press the lower ones flat.
 */
export type Scale = "linear" | "log" | "percent" | "growth"

/** What a line says on a day: its value, or what has become of it since the first day in view. */
export function valueOn({ values, pane }: Pick<TimeSeries, "values" | "pane">, day: number, from: number, scale?: Scale): number | null {
  const value = values[day] ?? null
  if (value === null || pane || (scale !== "percent" && scale !== "growth")) return value
  for (let i = from; i <= day; i++) if (values[i] != null) return scale === "growth" ? value / values[i]! : (value / values[i]! - 1) * 100
  return null
}
/** A whole line on that scale, as it is drawn. */
export function since(values: (number | null)[], from: number): (number | null)[] {
  const start = values.slice(from).find((value) => value != null)
  return start ? values.map((value) => (value == null ? null : value / start)) : values
}

/** Whether that value is a change in %, to be written with its sign, and the text of one that is not. */
export const isChange = (s: Pick<TimeSeries, "pane">, scale?: Scale) => scale === "percent" && !s.pane
export const textOf = (s: Pick<TimeSeries, "format" | "pane">, value: number, format: TimeFormat, scale?: Scale) => (isChange(s, scale) ? pct(value) : formatOf(s.format ?? format)(value))
