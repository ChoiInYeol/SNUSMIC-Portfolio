import { readOrder, writeOrder } from "./order.ts"
import type { Report } from "./schemas.ts"

export type SortKey = "date" | "upside_pct" | "return_pct" | "peak_pct" | "days_to_target"
export type Sort = { key: SortKey; desc: boolean }
export const DEFAULT_SORT: Sort = { key: "date", desc: true }

/** The orders worth having. `slug` names one in the address; a click on a column's title gives `first`. */
export const SORTS: { slug: string; key: SortKey; first: "down" | "up"; down: string; up: string }[] = [
  { slug: "date", key: "date", first: "down", down: "최신순", up: "오래된순" },
  { slug: "now", key: "return_pct", first: "down", down: "현재 수익률 높은 순", up: "현재 수익률 낮은 순" },
  { slug: "peak", key: "peak_pct", first: "down", down: "최고 수익률 높은 순", up: "최고 수익률 낮은 순" },
  { slug: "target", key: "upside_pct", first: "down", down: "목표 수익률 높은 순", up: "목표 수익률 낮은 순" },
  { slug: "days", key: "days_to_target", first: "up", down: "목표가에 늦게 도달한 순", up: "목표가에 빨리 도달한 순" },
]

/** Anything unknown is the newest first. */
export function readSort(text: string | null): Sort {
  const { key: slug, turned } = readOrder(text, SORTS.map((s) => s.slug), "date"), { key, first } = SORTS.find((s) => s.slug === slug)!
  return { key, desc: (first === "down") !== turned }
}

export function writeSort({ key, desc }: Sort): string {
  const { slug, first } = SORTS.find((s) => s.key === key)!
  return writeOrder({ key: slug, turned: desc !== (first === "down") })
}

/** What a click on a column's title leads to: its own first order, then the other way round. */
export function nextSort(now: Sort, key: SortKey): Sort {
  return now.key === key ? { key, desc: !now.desc } : { key, desc: SORTS.find((s) => s.key === key)!.first === "down" }
}

export function compareReports(a: Report, b: Report, { key, desc }: Sort): number {
  const x = a[key], y = b[key]
  if (x == null && y == null) return 0
  if (x == null) return 1
  if (y == null) return -1
  const order = x < y ? -1 : x > y ? 1 : 0
  return desc ? -order : order
}
