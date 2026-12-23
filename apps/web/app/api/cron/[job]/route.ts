import { NextResponse } from "next/server";
import { dispatchScheduled, secretMatches } from "@/lib/telegram/bot";

export const runtime = "nodejs";
export const dynamic = "force-dynamic";
const headers = { "Cache-Control": "no-store" };

const WORKFLOWS = new Map([["refresh", "refresh-daily.yml"], ["stops", "stop-watch.yml"]]);

/** A job that never starts leaves no run to report on itself: the token has expired, or GitHub is down. */
async function warn(workflow: string) {
  const token = process.env.TELEGRAM_BOT_TOKEN, chat = process.env.TELEGRAM_CHAT_ID;
  if (!token || !chat) return;
  await fetch(`https://api.telegram.org/bot${token}/sendMessage`, {
    method: "POST", headers: { "Content-Type": "application/json" }, signal: AbortSignal.timeout(8000),
    body: JSON.stringify({ chat_id: chat, text: `예약 작업 ${workflow}을 시작하지 못했습니다. GitHub 토큰 만료 여부를 확인해 주세요.\nhttps://github.com/ChoiInYeol/SNUSMIC-Portfolio/actions` }),
  }).catch(() => undefined);
}

// Vercel Cron (vercel.json) calls this on schedule with `Authorization: Bearer $CRON_SECRET`.
// It only starts the job's workflow; the work itself runs on GitHub Actions.
export async function GET(request: Request, { params }: { params: Promise<{ job: string }> }) {
  const secret = process.env.CRON_SECRET ?? "";
  if (!secret) return NextResponse.json({ error: "Cron unavailable" }, { status: 503, headers });
  if (!secretMatches(`Bearer ${secret}`, request.headers.get("authorization"))) {
    return NextResponse.json({ error: "Unauthorized" }, { status: 401, headers });
  }
  const workflow = WORKFLOWS.get((await params).job);
  if (!workflow) return NextResponse.json({ error: "Unknown job" }, { status: 404, headers });
  try {
    const result = await dispatchScheduled(workflow, {
      githubToken: process.env.TELEGRAM_REFRESH_ENABLED === "true" ? process.env.TELEGRAM_ACTIONS_TOKEN : undefined,
      repository: process.env.TELEGRAM_GITHUB_REPOSITORY ?? "ChoiInYeol/SNUSMIC-Portfolio" });
    if (result === "unconfigured") await warn(workflow);
    return NextResponse.json({ result }, { status: result === "unconfigured" ? 503 : 200, headers });
  } catch {
    await warn(workflow);
    // A non-2xx response shows up as a failed cron invocation in Vercel; no token-bearing error text leaves here.
    return NextResponse.json({ error: "Dispatch failed" }, { status: 502, headers });
  }
}
