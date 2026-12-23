import { rateSpan, type Span } from "./intervals.ts"
import type { Stats } from "./schemas.ts"

/** A group of reports by one value at publication, and how many of them doubled. */
export type Group = { label: string; n: number; odds: Span }
/** `apart`: the highest third doubled more or less often than the lowest beyond what chance explains, all features counted. */
export type Factor = { key: string; label: string; desc: string; thirds: Group[]; apart: boolean }

/** How often chance alone gives a normal value this far from zero (Abramowitz and Stegun 7.1.26). */
function chance(z: number): number {
  const x = Math.abs(z) / Math.SQRT2, t = 1 / (1 + 0.3275911 * x)
  return ((((1.061405429 * t - 1.453152027) * t + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * Math.exp(-x * x)
}

/**
 * Look at eleven features and one in two times some difference is luck. So the smallest chances are held against
 * stricter limits (Benjamini and Hochberg): of the features called different, one in twenty is expected to be luck.
 */
export function beyondLuck(chances: number[]): boolean[] {
  const order = [...chances].sort((a, b) => a - b), limit = Math.max(-1, ...order.filter((chance, rank) => chance <= (0.05 * (rank + 1)) / order.length))
  return chances.map((chance) => chance <= limit)
}

const text = (value: number | null, unit: string) => (value === null ? "" : `${value.toFixed(unit === "배" ? 1 : 0)}${unit}`)

/** What a report's share looked like at publication, the factor with the widest difference first. */
export function factorsOf({ features, lift }: Pick<Stats, "features" | "lift">): Factor[] {
  const all = features.flatMap(({ key, label, desc, unit }) => {
    const bins = lift[key]?.bins ?? [], low = bins[0], high = bins.at(-1)
    if (bins.length !== 3 || !low || !high) return []
    const names = [`${text(low.hi, unit)} 미만`, `${text(bins[1]!.lo, unit).replace(unit, "")}~${text(bins[1]!.hi, unit)}`, `${text(high.lo, unit)} 이상`]
    const p = low.success / low.n, q = high.success / high.n, error = Math.sqrt((p * (1 - p)) / low.n + (q * (1 - q)) / high.n)
    return [{ key, label, desc, thirds: bins.map((b, i) => ({ label: names[i]!, n: b.n, odds: rateSpan(b.success, b.n)! })), chance: chance((q - p) / error) }]
  }), apart = beyondLuck(all.map((f) => f.chance))
  return all.map(({ chance: _, ...f }, i) => ({ ...f, apart: apart[i]! })).sort((a, b) => Math.abs(b.thirds[2]!.odds.mid - b.thirds[0]!.odds.mid) - Math.abs(a.thirds[2]!.odds.mid - a.thirds[0]!.odds.mid))
}
