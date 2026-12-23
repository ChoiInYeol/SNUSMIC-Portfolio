import { download } from "@/lib/download"
import { compareReports, DEFAULT_SORT } from "@/lib/report-sort"
import type { Report } from "@/lib/schemas"

export { compareReports, DEFAULT_SORT }

/**
 * The report list is too large to inline in every page (≈750 KB). Pages render the first page of the default
 * view on the server; the browser then downloads every row once (lib/download.ts).
 */
export const REPORT_PAGE = 10

/** What the table shows before anyone touches it: reports since 2019-07, newest first. */
export function defaultView(rows: Report[]): Report[] {
  return rows.filter((r) => r.modern).sort((a, b) => compareReports(a, b, DEFAULT_SORT))
}

export const loadReports = (): Promise<Report[]> => download("reports").then((doc) => doc.reports)
