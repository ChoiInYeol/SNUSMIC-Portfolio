import "server-only"

import { clubLabel, industryOf, marketData, reportsData, rsHistoryData, sectorOf, sectorsData, shareOf, stockOf, stocksData, strategiesData } from "@/lib/data"
import { compareReports, DEFAULT_SORT } from "@/lib/report-rows"
import { isFund } from "@/lib/search"
import { entryOf, entryText } from "@/lib/signals"
import { weightText } from "@/lib/sizing"
import { placesOf } from "@/lib/standing"
import { strategyPath } from "@/lib/strategies"
import { standingOf, standingText } from "@/lib/todo"

const INDEX = { KS: { key: "KOSPI", label: "코스피" }, KQ: { key: "KOSDAQ", label: "코스닥" }, US: { key: "SP500", label: "S&P 500" } } as const
const VENUE: Record<string, string> = { KS: "코스피", KQ: "코스닥" }
const FIVE_YEARS = 5 * 365 * 86_400_000

/** All the site knows about one share, put together for its page. Null for a code that is not in the universe. */
export function sharePage(ticker: string) {
  const share = shareOf(ticker)
  if (!share) return null
  const { market } = share
  const reports = reportsData.reports.filter((r) => r.ticker === ticker).sort((a, b) => compareReports(a, b, DEFAULT_SORT))
    .map((r) => ({ ...r, club_label: clubLabel(r.club).split(" ").at(-1)! }))
  const strategies = strategiesData.flatMap((s) => {
    const standing = standingOf(s, ticker)
    if (!standing) return []
    const { state, item } = standing, place = `지금 ${item?.rank}위`, entry = item && entryOf(item)
    return {
      key: s.key, href: strategyPath(s.key), as_of: s.as_of, item, state: { sell: "매도 예정", buy: "매수 예정", held: "전략 보유", next: s.trend ? "매수 대기" : place, listed: place }[state],
      text: `${standingText(s, standing, null)}${item && (state === "buy" || state === "held") ? ` 비중은 ${weightText(item.weight_pct)}입니다.` : ""}`,
      entry: entry ? entryText(entry, s) : null,
    }
  })
  const priced = strategies.find((s) => s.item)?.item, sector = sectorOf(market, share.industry), history = rsHistoryData.shares[ticker]
  const { as_of, funds } = marketData.funds[market], ranked = funds.find((f) => f.ticker === ticker), fund = isFund(share)
  const stock = stockOf(ticker), smallest = Math.max(...stocksData.stocks.map((s) => (s.market === market ? s.size ?? 0 : 0)))
  return {
    share, reports, stock,
    /** Its place by size, value and growth; empty for a share that is not ranked. */
    places: stock ? placesOf(stock, smallest) : [],
    industry: industryOf(market, share.industry),
    /** What the strategies do with it, as of their last evening. */
    strategies,
    /** The last close the pipeline published, for the few shares it publishes one for. */
    close: priced ? { price: priced.price, day: priced.quote_date } : ranked ? { price: ranked.close, day: as_of } : null,
    /** An ETF: what it holds, and its place if it is one of the sector ETFs. The all-weather mix's are named after what they hold, so an American one goes by its code. */
    fund: fund ? { holds: ranked?.sector ?? (market === "US" && share.name !== ticker ? share.name : null), ranked, of: funds.length } : null,
    title: fund && market === "US" ? ticker : share.name,
    venue: market === "US" ? "미국" : VENUE[share.symbol?.split(".").at(-1) ?? ""] ?? "국내",
    index: INDEX[market === "US" ? "US" : share.symbol?.endsWith(".KQ") ? "KQ" : "KS"],
    sector: sector && { label: `${share.industry} 업종`, weeks: sectorsData.weeks[market], values: sector.index },
    rsHistory: history && { weeks: rsHistoryData.weeks[market], values: history.match(/../g)!.map(Number) },
    long: share.since != null && Date.parse(reportsData.as_of) - Date.parse(share.since) > FIVE_YEARS - 365 * 86_400_000,
  }
}
export type SharePage = NonNullable<ReturnType<typeof sharePage>>
