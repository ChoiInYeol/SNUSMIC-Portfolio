/** 95% intervals for small samples. Both follow from the counts alone, so a page shows the same numbers every time. */
const Z = 1.96

/** A measured value and the range the true one may lie in; no range when there are too few to say. */
export type Span = { mid: number; range: [number, number] | null }

/** The range a true rate may lie in after `hits` of `n` (Wilson), in %. */
export function rateInterval(hits: number, n: number): [number, number] {
  if (!n) return [0, 100]
  const p = hits / n, z2 = (Z * Z) / n
  const middle = (p + z2 / 2) / (1 + z2), half = (Z * Math.sqrt((p * (1 - p)) / n + z2 / (4 * n))) / (1 + z2)
  return [Math.max(0, middle - half) * 100, Math.min(1, middle + half) * 100]
}

export function median(values: number[]): number | null {
  if (!values.length) return null
  const sorted = [...values].sort((a, b) => a - b), half = sorted.length >> 1
  return sorted.length % 2 ? sorted[half]! : (sorted[half - 1]! + sorted[half]!) / 2
}

/** The range a true median may lie in, read off the ordered values. Null below six: no such range covers 95%. */
export function medianInterval(values: number[]): [number, number] | null {
  const n = values.length
  if (n < 6) return null
  const sorted = [...values].sort((a, b) => a - b), off = (Z * Math.sqrt(n)) / 2
  const low = Math.max(1, Math.floor(n / 2 - off)), high = Math.min(n, Math.ceil(n / 2 + 1 + off))
  return [sorted[low - 1]!, sorted[high - 1]!]
}

export const rateSpan = (hits: number, n: number): Span | null => (n ? { mid: (hits / n) * 100, range: rateInterval(hits, n) } : null)
export function medianSpan(values: number[]): Span | null {
  const mid = median(values)
  return mid === null ? null : { mid, range: medianInterval(values) }
}

/**
 * The hit rate a club would have if each of its reports did as well as the average report of the same year, in %.
 * Clubs that wrote more in good years are not better for it.
 */
export function expectedRate(own: { year: number; n: number }[], all: Map<number, { hits: number; n: number }>): number | null {
  let expected = 0, n = 0
  for (const y of own) {
    const year = all.get(y.year)
    if (!year?.n) continue
    expected += (y.n * year.hits) / year.n
    n += y.n
  }
  return n ? (expected / n) * 100 : null
}
