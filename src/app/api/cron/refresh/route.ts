import { NextResponse } from "next/server";
import { requestScheduledRefresh, secretMatches } from "@/lib/telegram-bot";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
const headers = { "Cache-Control": "no-store" };

// Vercel Cron (vercel.json) calls this on schedule with `Authorization: Bearer $CRON_SECRET`.
// It only starts the refresh-daily workflow; the pipeline itself still runs on GitHub Actions.
export async function GET(request: Request) {
  const secret = process.env.CRON_SECRET ?? "";
  if (!secret) return NextResponse.json({ error: "Cron unavailable" }, { status: 503, headers });
  if (!secretMatches(`Bearer ${secret}`, request.headers.get("authorization"))) {
    return NextResponse.json({ error: "Unauthorized" }, { status: 401, headers });
  }
  try {
    const result = await requestScheduledRefresh({
      githubToken: process.env.TELEGRAM_REFRESH_ENABLED === "true" ? process.env.TELEGRAM_ACTIONS_TOKEN : undefined,
      repository: process.env.TELEGRAM_GITHUB_REPOSITORY ?? "ChoiInYeol/SNUSMIC-Portfolio" });
    return NextResponse.json({ result }, { status: result === "unconfigured" ? 503 : 200, headers });
  } catch {
    // A non-2xx response shows up as a failed cron invocation in Vercel; no token-bearing error text leaves here.
    return NextResponse.json({ error: "Dispatch failed" }, { status: 502, headers });
  }
}
