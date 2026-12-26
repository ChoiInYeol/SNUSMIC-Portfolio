import { num } from "./format.ts"
import type { Stock } from "./schemas.ts"

// Percentiles are published so that 99 is the good end, which for PER and PBR is the lowest. Here every row runs from low to high.
const MEASURES = [
  { key: "earnings", label: "PER", flip: true }, { key: "book", label: "PBR", flip: true }, { key: "roe", label: "ROE", flip: false },
  { key: "growth", label: "영업이익 증가율", flip: false }, { key: "foreign", label: "외국인 지분율", flip: false }, { key: "dividend", label: "배당수익률", flip: false },
] as const

/** `at` runs from 0, the lowest, to 100; `text` says it with the number apart: 상위 12%, 3위. */
export type Place = { key: string; label: string; at: number; text: readonly [string, string] }

/** Where the share stands in its market. Ranks only: the figures behind them may not be shown. `smallest` is the last rank by size. */
export function placesOf(stock: Stock, smallest: number): Place[] {
  return [
    ...(stock.size ? [{ key: "size", label: "시가총액", at: 100 * (1 - (stock.size - 1) / smallest), text: ["", `${num(stock.size)}위`] as const }] : []),
    ...MEASURES.flatMap(({ key, label, flip }) => {
      const rank = stock[key], at = rank == null ? null : flip ? 100 - rank : rank
      return at == null ? [] : [{ key, label, at, text: [at >= 50 ? "상위 " : "하위 ", `${at >= 50 ? 100 - at : at}%`] as const }]
    }),
  ]
}
