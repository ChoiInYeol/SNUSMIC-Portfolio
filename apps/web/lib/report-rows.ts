import { download } from "@/lib/download"
import type { Report } from "@/lib/schemas"

/**
 * The report list is too large to inline in every page (≈750 KB). Pages render the first page of the default
 * view on the server; the browser then downloads every row once (lib/download.ts).
 */
export const REPORT_PAGE = 10

export type SortKey = "date" | "upside_pct" | "return_pct" | "peak_pct"
export type Sort = { key: SortKey; desc: boolean }
export const DEFAULT_SORT: Sort = { key: "date", desc: true }

export function compareReports(a: Report, b: Report, { key, desc }: Sort): number {
  const x = a[key], y = b[key]
  if (x == null && y == null) return 0
  if (x == null) return 1
  if (y == null) return -1
  const order = x < y ? -1 : x > y ? 1 : 0
  return desc ? -order : order
}

/** What the table shows before anyone touches it: reports since 2019-07, newest first. */
export function defaultView(rows: Report[]): Report[] {
  return rows.filter((r) => r.modern).sort((a, b) => compareReports(a, b, DEFAULT_SORT))
}

export const loadReports = (): Promise<Report[]> => download("reports").then((doc) => doc.reports)
