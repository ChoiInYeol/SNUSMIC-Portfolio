import { IconAlertTriangle } from "@tabler/icons-react"
import type { Metadata } from "next"
import { Alert, AlertTitle } from "@workspace/ui/components/alert"

import { IndexStrip } from "@/components/live/index-strip"
import { MarketBoard } from "@/components/market/market-board"
import { PageHeader } from "@/components/page-header"
import { WatchList } from "@/components/watch/watch-list"
import { clubsData, heldItems, ideasData, marketData, sectorsData, shareOf, stocksData } from "@/lib/data"
import { date } from "@/lib/format"
import { marks } from "@/lib/marks"
import { rotationOf, RS_TEXT } from "@/lib/rotation"
import type { Market } from "@/lib/schemas"
import { STOCK_PAGE } from "@/lib/stock-rows"

export const metadata: Metadata = {
  title: "시장",
  description: "국내와 미국에서 지금 강한 업종과 약한 업종, 업종 ETF 순위를 보고, 조건에 맞는 종목을 찾습니다.",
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
        description={`지금 강한 업종과 종목을 찾습니다. ${RS_TEXT}`}
        meta={`국내 ${date(m.as_of_by_market.KR)}, 미국 ${date(m.as_of_by_market.US)} 종가 기준`}
      />
      {daysBetween(m.as_of, ideasData.as_of) > STALE_DAYS && (
        <Alert className="mb-8">
          <IconAlertTriangle aria-hidden />
          <AlertTitle>{date(m.as_of)} 이후 새 자료를 받지 못했습니다. RS와 수익률은 그날 종가로 계산한 값입니다.</AlertTitle>
        </Alert>
      )}
      <IndexStrip closes={ideasData.indices} />
      <WatchList className="mb-10" />
      <MarketBoard
        years={both(yearOf)}
        heldIndustries={both((market) => [...new Set(heldItems.flatMap((i) => (i.market === market && shareOf(i.ticker)?.industry) || []))])}
        funds={m.funds}
        overall={clubsData.all.hit_rate_pct}
        initial={both((market) => stocksData.stocks.filter((s) => s.market === market).slice(0, STOCK_PAGE))}
        totals={both((market) => stocksData.stocks.filter((s) => s.market === market).length)}
        marks={marks}
      />
      <p className="mt-8 max-w-3xl text-xs/relaxed text-muted-foreground">
        종목과 업종의 수익률에는 배당이 들어 있지 않고, ETF 수익률에는 분배금이 들어 있습니다. 업종 분류와 종목 주가는 네이버 증권, ETF 주가는 Yahoo Finance 자료입니다.
      </p>
    </>
  )
}
