import "server-only"

import { clubLabel, ideasData, industryOf, reportsData, rsHistoryData, sectorOf, sectorsData, shareOf, stockOf, stocksData, strategyData } from "@/lib/data"
import { compareReports, DEFAULT_SORT } from "@/lib/report-rows"
import { LIST_TEXT } from "@/lib/sizing"

import { tradesOf } from "./trade"

const INDEX = { KS: { key: "KOSPI", label: "코스피" }, KQ: { key: "KOSDAQ", label: "코스닥" }, US: { key: "SP500", label: "S&P 500" } } as const
const FIVE_YEARS = 5 * 365 * 86_400_000

/** All the site knows about one share, put together for its page. Null for a code that is not in the universe. */
export function sharePage(ticker: string) {
  const share = shareOf(ticker)
  if (!share) return null
  const { market } = share
  const reports = reportsData.reports.filter((r) => r.ticker === ticker).sort((a, b) => compareReports(a, b, DEFAULT_SORT))
    .map((r) => ({ ...r, club_label: clubLabel(r.club).split(" ").at(-1)! }))
  const held = strategyData.portfolio.positions.find((p) => p.ticker === ticker)
  const on = (kind: "items" | "waiting") => ideasData.lists.filter((l) => l[kind].some((i) => i.ticker === ticker))
  const priced = ideasData.lists.flatMap((l) => [...l.items, ...l.waiting]).find((i) => i.ticker === ticker)
  const sector = sectorOf(market, share.industry), history = rsHistoryData.shares[ticker]
  // Bought as part of the all-weather mix: no rank, no industry, no club writes about it. Its name is what it holds, so its code leads.
  const fund = share.rs == null && !share.industry && share.reports === 0 && share.market === "US"
  return {
    share, reports, held,
    stock: stockOf(ticker),
    industry: industryOf(market, share.industry),
    trades: tradesOf(strategyData.portfolio.fills.filter((f) => f.ticker === ticker)),
    lists: [
      { kind: "매수 후보", titles: on("items").map((l) => LIST_TEXT[l.key].title) },
      { kind: "매수 대기", titles: on("waiting").map((l) => LIST_TEXT[l.key].title) },
    ].filter((l) => l.titles.length > 0),
    /** The last close the pipeline published, for the few shares it publishes one for. */
    close: held ? { price: held.price, day: held.quote_date } : priced?.price != null ? { price: priced.price, day: priced.quote_date } : null,
    fund, title: fund ? ticker : share.name,
    /** Some US shares are known by their code alone. */
    named: share.name !== ticker,
    index: INDEX[market === "US" ? "US" : share.symbol?.endsWith(".KQ") ? "KQ" : "KS"],
    sector: sector && { label: `${share.industry} 업종`, weeks: sectorsData.weeks[market], values: sector.index },
    rsHistory: history && { weeks: rsHistoryData.weeks[market], values: history.match(/../g)!.map(Number) },
    smallest: Math.max(...stocksData.stocks.map((s) => (s.market === market ? s.size ?? 0 : 0))),
    long: share.since != null && Date.parse(reportsData.as_of) - Date.parse(share.since) > FIVE_YEARS - 365 * 86_400_000,
  }
}
export type SharePage = NonNullable<ReturnType<typeof sharePage>>
