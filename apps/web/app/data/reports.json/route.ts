import { reportsData } from "@/lib/data"

// Written once by `next build` from the zod-parsed data; the report table loads it after the first page renders.
export const dynamic = "force-static"

export function GET() {
  return Response.json(reportsData.reports)
}
