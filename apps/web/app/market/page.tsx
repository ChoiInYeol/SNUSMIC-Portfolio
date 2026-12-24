import { IconAlertTriangle } from "@tabler/icons-react"
import type { Metadata } from "next"
import { Alert, AlertTitle } from "@workspace/ui/components/alert"

import { IndexStrip } from "@/components/live/index-strip"
import { MarketBoard } from "@/components/market/market-board"
import { PageHeader } from "@/components/page-header"
import { WatchList } from "@/components/watch/watch-list"
import { clubsData, ideasData, marketData, sectorsData, shareOf, stocksData } from "@/lib/data"
import { date } from "@/lib/format"
import { marks } from "@/lib/marks"
import { rotationOf } from "@/lib/rotation"
import type { Market } from "@/lib/schemas"
import { STOCK_PAGE } from "@/lib/stock-rows"

export const metadata: Metadata = {
  title: "시장",
  description: "국내와 미국 업종의 강약과 방향, 조건에 맞는 종목 찾기.",
}

const STALE_DAYS = 5 // a long weekend apart is normal; more means the data stopped arriving
const daysBetween = (from: string, to: string) => (Date.parse(to) - Date.parse(from)) / 86_400_000

function yearOf(market: Market) {
  const mine = <T extends { market: Market }>(rows: T[]) => rows.filter((r) => r.market === market)
  return rotationOf(market, marketData.as_of_by_market[market], mine(marketData.industries), { weeks: sectorsData.weeks[market], all: sectorsData.all[market], industries: mine(sectorsData.industries) })
}

export default function MarketPage() {
  const m = marketData
  const both = <T,>(of: (market: Market) => T): Record<Market, T> => ({ KR: of("KR"), US: of("US") })
  return (
    <>
      <PageHeader
        title="시장"
        description="RS는 최근 1년 수익률을 같은 시장 종목과 비교한 순위로, 99가 가장 강합니다. 업종의 RS는 종목들의 중앙값입니다."
        meta={`국내 ${date(m.as_of_by_market.KR)}, 미국 ${date(m.as_of_by_market.US)} 종가 기준`}
      />
      {daysBetween(m.as_of, ideasData.as_of) > STALE_DAYS && (
        <Alert className="mb-8">
          <IconAlertTriangle aria-hidden />
          <AlertTitle>{date(m.as_of)} 이후 갱신되지 않았습니다</AlertTitle>
        </Alert>
      )}
      <IndexStrip closes={ideasData.indices} />
      <WatchList className="mb-10" />
      <MarketBoard
        years={both(yearOf)}
        heldIndustries={both((market) => [...new Set(ideasData.items.flatMap((i) => (i.market === market && shareOf(i.ticker)?.industry) || []))])}
        overall={clubsData.all.hit_rate_pct}
        initial={both((market) => stocksData.stocks.filter((s) => s.market === market).slice(0, STOCK_PAGE))}
        totals={both((market) => stocksData.stocks.filter((s) => s.market === market).length)}
        marks={marks}
      />
      <p className="mt-8 max-w-3xl text-xs/relaxed text-muted-foreground">
        수익률은 배당 제외입니다. 업종 분류와 일봉 출처: 네이버 증권
      </p>
    </>
  )
}
