import { timingSafeEqual } from "node:crypto";
import { z } from "zod";
import { SITE } from "../links.ts";
import { KEYS, STRATEGIES } from "../strategies.ts";

const PersonSchema = z.object({ id: z.number().int(), is_bot: z.boolean() });
const MessageSchema = z.object({
  message_id: z.number().int(), date: z.number().int(), text: z.string().optional(),
  chat: z.object({ id: z.number().int(), type: z.string() }),
  from: PersonSchema.optional(),
  forward_origin: z.unknown().optional(),
});
/** A button under a message of the bot was pressed: `message` is the one it stands under. */
const PressSchema = z.object({ id: z.string(), from: PersonSchema, message: MessageSchema.optional(), data: z.string().optional() });
export const TelegramUpdateSchema = z.object({ update_id: z.number().int().nonnegative(), message: MessageSchema.optional(), callback_query: PressSchema.optional() });
export type TelegramUpdate = z.infer<typeof TelegramUpdateSchema>;
export type TelegramMessage = z.infer<typeof MessageSchema>;
export type BotConfig = { secret: string; chatId: string; userId: string; allowedChatIds?: string[]; githubToken?: string; repository: string };
type GithubFetch = typeof fetch;

export function secretMatches(actual: string, supplied: string | null): boolean {
  if (!actual || !supplied) return false;
  const a = Buffer.from(actual), b = Buffer.from(supplied);
  return a.length === b.length && timingSafeEqual(a, b);
}

/** What was asked. A pressed button asks as if its words had been typed by the one who pressed it, and only for a share: what comes with a press can be forged. */
export function messageOf({ message, callback_query: press }: TelegramUpdate): TelegramMessage | undefined {
  if (!press) return message;
  return press.message && press.data?.startsWith("/stock ") ? { ...press.message, from: press.from, text: press.data } : undefined;
}

export function roleFor(m: TelegramMessage, config: BotConfig): "admin" | "member" | null {
  if (!m.from || m.from.is_bot || m.forward_origin) return null;
  const owner = config.userId || (m.chat.type === "private" ? config.chatId : "");
  const allowed = new Set([config.chatId, ...(config.allowedChatIds ?? []), owner]);
  if (!allowed.has(String(m.chat.id))) return null;
  if (owner !== "" && String(m.from.id) === owner) return "admin";
  return ["group", "supergroup"].includes(m.chat.type) ? "member" : null;
}

/** `personal`: in a chat of two, where words without a command are read as well. */
export function help(role: "admin" | "member", personal: boolean): string {
  const asks: [string, string][] = [
    ["/today", "오늘 할 일. 두 전략이 지금 사고파는 종목"],
    ["/portfolio", "현재 포트폴리오. 두 전략이 보유한 종목과 비중, 수익률"],
    ["/stock 삼성전자", "종목 분석. 차트, 상대강도, 업종, 학회 리포트. 끝에 6개월이나 5년을 붙이면 그 기간의 차트"],
    ["/buy 3000만", "두 전략에 각각 그 금액을 넣을 때 살 종목과 수량"],
    ...KEYS.map((key): [string, string] => [`/${key} 3000만`, `${STRATEGIES[key].name}만`]),
    ["/odds 3000만 월 200만 10억 10년", "목표 금액에 닿을 확률"],
    ...(role === "admin" ? [["/refresh", "시세와 리포트 새로 받기"] as [string, string]] : []),
  ];
  return [...asks.map(([ask, what]) => `${ask}\n${what}`),
    [...(personal ? ["명령 없이 종목명만 보내면 그 종목을 분석하고, 금액만 보내면 두 전략의 종목과 수량을 알려 드립니다."] : []), "답은 그림으로 보냅니다. 끝에 텍스트를 붙이면 글로 보냅니다."].join("\n"),
    `${SITE}/strategy`].join("\n\n");
}

export function splitTelegram(text: string): string[] {
  const chunks: string[] = [];
  let remaining = text;
  while (remaining) {
    const limit = 3500;
    if (remaining.length <= limit) { chunks.push(remaining); break; }
    // Keep complete rows together when possible.
    let end = remaining.lastIndexOf("\n\n", limit - 2);
    end = end > 0 ? end + 2 : remaining.lastIndexOf("\n", limit - 1) + 1;
    if (end <= 0) end = limit;
    // Telegram counts UTF-16 units; never split a surrogate pair.
    if (/[\uD800-\uDBFF]/.test(remaining[end - 1] ?? "")) end--;
    chunks.push(remaining.slice(0, end));
    remaining = remaining.slice(end);
  }
  return chunks;
}

const RunsSchema = z.object({ workflow_runs: z.array(z.object({
  id: z.number().int(), display_title: z.string(), status: z.string(), html_url: z.url(),
})) });

// The scheduler's own trigger (Vercel Cron): GitHub's schedule starts hours late. Never queues behind a live run.
export async function dispatchScheduled(workflow: string, config: Pick<BotConfig, "githubToken" | "repository">,
  request: GithubFetch = fetch): Promise<"dispatched" | "active" | "unconfigured"> {
  if (!config.githubToken) return "unconfigured";
  if (!/^[\w.-]+\/[\w.-]+$/.test(config.repository)) throw new Error("Invalid repository");
  const base = `https://api.github.com/repos/${config.repository}/actions/workflows/${workflow}`;
  const headers = { Authorization: `Bearer ${config.githubToken}`, Accept: "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28", "Content-Type": "application/json" };
  const existing = await request(`${base}/runs?per_page=30`, { headers, cache: "no-store", signal: AbortSignal.timeout(8000) });
  if (!existing.ok) throw new Error("GitHub workflow lookup failed");
  if (RunsSchema.parse(await existing.json()).workflow_runs.some((r) => r.status !== "completed")) return "active";
  const response = await request(`${base}/dispatches`, { method: "POST", headers,
    body: JSON.stringify({ ref: "main" }), signal: AbortSignal.timeout(8000) });
  if (!response.ok) throw new Error("GitHub workflow dispatch failed");
  return "dispatched";
}

export async function requestRefresh({ update_id }: TelegramUpdate, config: BotConfig, request: GithubFetch = fetch): Promise<string> {
  if (!config.githubToken) return "갱신을 실행할 GitHub 토큰이 설정되어 있지 않습니다.";
  if (!/^[\w.-]+\/[\w.-]+$/.test(config.repository)) throw new Error("Invalid repository");
  const base = `https://api.github.com/repos/${config.repository}/actions/workflows/refresh-daily.yml`;
  const headers = { Authorization: `Bearer ${config.githubToken}`, Accept: "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28", "Content-Type": "application/json" };
  const existing = await request(`${base}/runs?per_page=100`, { headers, cache: "no-store", signal: AbortSignal.timeout(8000) });
  if (!existing.ok) throw new Error("GitHub workflow lookup failed");
  const runs = RunsSchema.parse(await existing.json()).workflow_runs;
  const prior = runs.find((r) => r.display_title === `refresh-daily · Telegram ${update_id}`);
  if (prior) return `이미 받은 요청입니다.\n${prior.html_url}`;
  const active = runs.find((r) => r.status !== "completed");
  if (active) return `이미 갱신하고 있습니다.\n${active.html_url}`;
  const response = await request(`${base}/dispatches`, { method: "POST", headers,
    body: JSON.stringify({ ref: "main", inputs: { telegram_request_id: String(update_id) } }), signal: AbortSignal.timeout(8000) });
  if (!response.ok) throw new Error("GitHub workflow dispatch failed");
  return `갱신을 시작했습니다. 끝나면 알려 드립니다.\nhttps://github.com/${config.repository}/actions/workflows/refresh-daily.yml`;
}
