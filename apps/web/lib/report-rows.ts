import { z } from "zod"

import { ReportSchema, type Report } from "@/lib/schemas"

/**
 * The report list is too large to inline in every page (≈800 KB). Pages render the first page of the default
 * view on the server; the browser then fetches every row once from /data/reports.json, which `next build`
 * writes from the zod-parsed lib/data.ts. The client parses it again: JSON is never cast.
 */
export const REPORT_PAGE = 25
export const REPORTS_URL = "/data/reports.json"

export type SortKey = "date" | "upside_pct" | "return_pct" | "peak_pct" | "alpha_pct"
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

let loading: Promise<Report[]> | null = null

export function loadReports(): Promise<Report[]> {
  loading ??= fetch(REPORTS_URL)
    .then((response) => {
      if (!response.ok) throw new Error(`report list: HTTP ${response.status}`)
      return response.json()
    })
    .then((json: unknown) => z.array(ReportSchema).parse(json))
    .catch((error: unknown) => {
      loading = null // let the next mount retry
      throw error
    })
  return loading
}
