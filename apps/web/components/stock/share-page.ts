import "server-only"

import { clubLabel, ideasData, industryOf, marketData, reportsData, rsHistoryData, sectorOf, sectorsData, shareOf, stockOf, stocksData } from "@/lib/data"
import { compareReports, DEFAULT_SORT } from "@/lib/report-rows"
import { isFund } from "@/lib/search"
import { waitingText, weightText } from "@/lib/sizing"

const INDEX = { KS: { key: "KOSPI", label: "코스피" }, KQ: { key: "KOSDAQ", label: "코스닥" }, US: { key: "SP500", label: "S&P 500" } } as const
const FIVE_YEARS = 5 * 365 * 86_400_000

/** All the site knows about one share, put together for its page. Null for a code that is not in the universe. */
export function sharePage(ticker: string) {
  const share = shareOf(ticker)
  if (!share) return null
  const { market } = share
  const reports = reportsData.reports.filter((r) => r.ticker === ticker).sort((a, b) => compareReports(a, b, DEFAULT_SORT))
    .map((r) => ({ ...r, club_label: clubLabel(r.club).split(" ").at(-1)! }))
  const held = ideasData.items.find((i) => i.ticker === ticker), waiting = ideasData.waiting.find((i) => i.ticker === ticker), priced = held ?? waiting
  const { trend } = ideasData, sector = sectorOf(market, share.industry), history = rsHistoryData.shares[ticker]
  const { as_of, funds } = marketData.funds[market], ranked = funds.find((f) => f.ticker === ticker), fund = isFund(share)
  return {
    share, reports,
    stock: stockOf(ticker),
    industry: industryOf(market, share.industry),
    /** What the strategy does with it, as of its last decision. */
    strategy: held ? { state: "전략 보유", text: `비중 ${weightText(held.weight_pct)}로 보유하고 있습니다.`, as_of: ideasData.as_of }
      : waiting ? { state: "매수 대기", text: `다음에 살 종목입니다. ${waitingText(trend.markets.find((m) => m.market === market)!, trend.average)}`, as_of: ideasData.as_of } : null,
    /** The last close the pipeline published, for the few shares it publishes one for. */
    close: priced ? { price: priced.price, day: priced.quote_date } : ranked ? { price: ranked.close, day: as_of } : null,
    /** An ETF: what it holds, and its place if it is one of the sector ETFs. The all-weather mix's are named after what they hold, so an American one goes by its code. */
    fund: fund ? { holds: ranked?.sector ?? (market === "US" && share.name !== ticker ? share.name : null), ranked, of: funds.length } : null,
    title: fund && market === "US" ? ticker : share.name,
    index: INDEX[market === "US" ? "US" : share.symbol?.endsWith(".KQ") ? "KQ" : "KS"],
    sector: sector && { label: `${share.industry} 업종`, weeks: sectorsData.weeks[market], values: sector.index },
    rsHistory: history && { weeks: rsHistoryData.weeks[market], values: history.match(/../g)!.map(Number) },
    smallest: Math.max(...stocksData.stocks.map((s) => (s.market === market ? s.size ?? 0 : 0))),
    long: share.since != null && Date.parse(reportsData.as_of) - Date.parse(share.since) > FIVE_YEARS - 365 * 86_400_000,
  }
}
export type SharePage = NonNullable<ReturnType<typeof sharePage>>
