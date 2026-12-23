import { z } from "zod"

import type { Report, StrategyPage } from "@/lib/schemas"

import { toRows, type Columns } from "./columns.ts"

/** Every purchase the model book has sold again. scripts/publish-data.ts writes them all to a public file; the page itself carries the first few. */
const Trade = z.object({
  market: z.enum(["KR", "US"]), ticker: z.string(), name: z.string(), club: z.string(), // the club's key
  bought: z.iso.date(), sold: z.iso.date(), days: z.number().int(), entry: z.number(), exit: z.number(), return_pct: z.number(), pnl_krw: z.number(),
})
export type Trade = z.infer<typeof Trade>
export const TRADES_FILE = "trades"

/** Newest sale first. The club is that of the last buy report before the purchase: the rule buys at the open after a report. */
export function closedTrades(fills: StrategyPage["portfolio"]["fills"], reports: Report[], nameOf: (ticker: string) => string | undefined): Trade[] {
  const calls = new Map<string, Report[]>()
  for (const r of reports) if (r.date && r.stance !== "sell") calls.set(`${r.market}:${r.ticker}`, [...(calls.get(`${r.market}:${r.ticker}`) ?? []), r])
  return fills.filter((f) => f.side === "sell").map((f) => {
    const before = (calls.get(`${f.market}:${f.ticker}`) ?? []).filter((r) => r.date! <= f.entry_date)
    return {
      market: f.market, ticker: f.ticker, name: nameOf(f.ticker) ?? f.name, club: before.reduce<Report | null>((last, r) => (last && last.date! >= r.date! ? last : r), null)?.club ?? "",
      bought: f.entry_date, sold: f.date, days: Math.round((Date.parse(f.date) - Date.parse(f.entry_date)) / 86_400_000),
      entry: f.entry_price, exit: f.price, return_pct: f.return_pct ?? 0, pnl_krw: f.pnl_krw ?? 0,
    }
  }).sort((a, b) => b.sold.localeCompare(a.sold))
}

export const RESULTS = { all: "전체", win: "이익", loss: "손실" } as const
export type Filter = { result: string; year: string; club: string; word: string }
export function matches(t: Trade, { result, year, club, word }: Filter): boolean {
  const text = word.trim().toLowerCase()
  return (result === "all" || (result === "win") === t.return_pct > 0) && (year === "all" || t.sold.startsWith(year)) && (club === "all" || t.club === club)
    && (!text || t.name.toLowerCase().includes(text) || t.ticker.toLowerCase().includes(text))
}

export type Summary = { n: number; wins: number; average: number; win: number | null; loss: number | null; days: number; best: number; bestShare: number | null; returns: number[] }
const mean = (values: number[]) => (values.length ? values.reduce((a, b) => a + b, 0) / values.length : null)

/** Best first: the order in which the picture draws them. */
export const byReturn = (trades: Trade[]) => [...trades].sort((a, b) => b.return_pct - a.return_pct)

/** How the trades went. `bestShare` is the part of all gains in won, in %, made by the `best` highest returns: a twentieth of the trades, ten at most. */
export function summarize(trades: Trade[]): Summary | null {
  if (!trades.length) return null
  const sorted = byReturn(trades), won = sorted.filter((t) => t.return_pct > 0)
  const best = Math.min(10, Math.ceil(trades.length / 20)), gain = (some: Trade[]) => some.reduce((sum, t) => sum + Math.max(t.pnl_krw, 0), 0), total = gain(won)
  return {
    n: trades.length, wins: won.length, average: mean(trades.map((t) => t.return_pct))!, days: Math.round(mean(trades.map((t) => t.days))!),
    win: mean(won.map((t) => t.return_pct)), loss: mean(trades.filter((t) => t.return_pct <= 0).map((t) => t.return_pct)),
    best, bestShare: total && won.length > best ? (gain(won.slice(0, best)) / total) * 100 : null, returns: sorted.map((t) => t.return_pct),
  }
}

let loading: Promise<Trade[]> | null = null
/** All of them, once per visit. A failure can be tried again. */
export function loadTrades(): Promise<Trade[]> {
  loading ??= fetch(`/data/${TRADES_FILE}.json`)
    .then((response) => { if (!response.ok) throw new Error(`trades: HTTP ${response.status}`); return response.json() as Promise<Columns> })
    .then((columns) => z.array(Trade).parse(toRows(columns)))
    .catch((error: unknown) => { loading = null; throw error })
  return loading
}
