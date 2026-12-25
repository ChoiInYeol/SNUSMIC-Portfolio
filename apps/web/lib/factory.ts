import { pct } from "./format.ts"

/** A difference to the KOSPI in words: 연 0.4%p 높음. What is rounded to zero is neither. `ends` are the words for above, below and level. */
export function besideIndex(gap: number, per = "연 ", [above, below, level] = ["높음", "낮음", "차이 없음"]): string {
  const text = pct(Math.abs(gap), 1, false)
  return text === pct(0, 1, false) ? level! : `${per}${text}p ${gap > 0 ? above : below}`
}

/** The year a line fell furthest behind the KOSPI, null if it never did. */
export function worstYear(years: number[], gaps: (number | null)[]): { year: number; gap: number } | null {
  let worst: { year: number; gap: number } | null = null
  gaps.forEach((gap, i) => { if (gap !== null && gap < (worst?.gap ?? 0)) worst = { year: years[i]!, gap } })
  return worst
}

export type Stretch = { from: number; to: number; value: string }

/** Years with the same value one after the other, as stretches. */
export function stretches(years: number[], values: string[]): Stretch[] {
  const out: Stretch[] = []
  years.forEach((year, i) => {
    const before = out.at(-1)
    if (before && before.value === values[i] && before.to === year - 1) before.to = year
    else out.push({ from: year, to: year, value: values[i]! })
  })
  return out
}
export const spanText = ({ from, to }: Pick<Stretch, "from" | "to">) => (from === to ? `${from}년` : `${from}~${to}년`)

type Setting = { name: string; value: string }[]

/** How many conditions are not what they were the year before, on average. */
export function changesPerYear(settings: Setting[]): number {
  const steps = settings.slice(1).map((now, i) => now.filter((c, k) => c.value !== settings[i]![k]!.value).length)
  return steps.length ? steps.reduce((a, b) => a + b, 0) / steps.length : 0
}

/**
 * Dots on a line that must not hide each other: each takes the row nearest to the middle where the ones before it leave
 * room. Rows count from 0 in the middle, up and down in turns; `apart` is in the unit of the values.
 */
export function swarm(values: number[], apart: number): number[] {
  const order = values.map((_, i) => i).sort((a, b) => values[a]! - values[b]!), rows = new Array<number>(values.length).fill(0), ends = new Map<number, number>()
  for (const i of order) {
    let k = 0, row = 0
    while (ends.has(row) && values[i]! - ends.get(row)! < apart) { k++; row = k % 2 ? (k + 1) / 2 : -k / 2 }
    rows[i] = row
    ends.set(row, values[i]!)
  }
  return rows
}

const usual = (values: number[]) => { const count = (v: number) => values.filter((o) => o === v).length; return [...new Set(values)].sort((a, b) => count(b) - count(a) || a - b)[0] }

/** What sets each apart from the others of the same name: the conditions in which its choice is not the usual one among them. */
export function apart(combos: { name: string; at: number[] }[], axes: { name: string; values: string[] }[]): string[] {
  const names = [...new Set(combos.map((c) => c.name))]
  const common = new Map(names.map((name) => { const own = combos.filter((c) => c.name === name); return [name, axes.map((_, i) => usual(own.map((c) => c.at[i]!)))] }))
  return combos.map((c) => axes.flatMap((a, i) => (c.at[i] === common.get(c.name)![i] ? [] : [`${a.name}: ${a.values[c.at[i]!]}`])).join(", "))
}
