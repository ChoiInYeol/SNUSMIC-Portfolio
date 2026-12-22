import { IconAlertTriangle } from "@tabler/icons-react"
import type { Metadata } from "next"
import { Alert, AlertDescription, AlertTitle } from "@workspace/ui/components/alert"
import Link from "next/link"

import { BookStanding } from "@/components/market/book-standing"
import { MarketBoard } from "@/components/market/market-board"
import { PageHeader } from "@/components/page-header"
import { Section } from "@/components/section"
import { bookStrategy, marketData, reportedTickers, stocksData } from "@/lib/data"
import { date, num } from "@/lib/format"
import type { Market } from "@/lib/schemas"
import { STOCK_PAGE } from "@/lib/stock-rows"

export const metadata: Metadata = {
  title: "시장",
  description: "국내와 미국의 시가총액 상위 종목을 상대강도(RS)로 줄 세우고 업종 추세를 네 가지로 나눴습니다.",
}

const STALE_DAYS = 5 // a long weekend apart is normal; more means the data stopped arriving
const daysBetween = (from: string, to: string) => (Date.parse(to) - Date.parse(from)) / 86_400_000

export default function MarketPage() {
  const m = marketData
  const of = (market: Market) => stocksData.stocks.filter((s) => s.market === market)
  const stocks = { KR: of("KR"), US: of("US") }
  const positions = m.book.positions
  const strong = positions.filter((p) => p.rs != null && p.rs >= 80).length
  const fading = positions.filter((p) => p.stage === "둔화" || p.stage === "부진").length

  return (
    <>
      <PageHeader
        title="지금 강한 업종과 종목"
        description={`시가총액이 큰 국내 ${num(stocks.KR.length)}종목과 미국 ${num(stocks.US.length)}종목을 최근 1년 수익률로 줄 세우고 업종별로 묶었습니다. 학회 리포트와 상관없이 시장 전체를 봅니다.`}
        meta={`국내 ${date(m.as_of_by_market.KR)}, 미국 ${date(m.as_of_by_market.US)} 종가`}
      />
      {daysBetween(m.as_of, m.book.as_of) > STALE_DAYS && (
        <Alert className="mb-8">
          <IconAlertTriangle aria-hidden />
          <AlertTitle>{date(m.as_of)} 이후 갱신하지 못했습니다</AlertTitle>
          <AlertDescription>아래 순위와 업종 상태는 그날 종가로 계산한 값입니다.</AlertDescription>
        </Alert>
      )}
      <MarketBoard
        industries={m.industries}
        asOf={m.as_of_by_market}
        positions={positions}
        initial={{ KR: stocks.KR.slice(0, STOCK_PAGE), US: stocks.US.slice(0, STOCK_PAGE) }}
        totals={{ KR: stocks.KR.length, US: stocks.US.length }}
        reported={stocksData.stocks.map((s) => s.ticker).filter((t) => reportedTickers.has(t))}
      />
      <Section
        id="book"
        title="모델 포트폴리오는 어디에 있나"
        description={`${bookStrategy.name} 전략이 담은 ${positions.length}종목 중 ${strong}종목이 RS 80 이상이고, ${fading}종목은 식거나 약한 업종에 있습니다. 이 전략은 RS를 쓰지 않으므로 매매 신호가 아니라 참고입니다. 빈 점은 한 달 전, 찬 점은 지금의 RS입니다.`}
        action={<Link href="/strategy#portfolio" className="tap-area text-xs underline-offset-4 hover:underline">보유와 매매 대기 보기</Link>}
      >
        <BookStanding positions={positions} />
      </Section>
      <p className="mt-8 max-w-3xl text-xs/relaxed text-muted-foreground">
        업종 분류와 계산에 쓴 일봉의 출처는 네이버 증권입니다. 수익률에는 배당이 빠져 있고, 업종 지도에는 종목이 5개 이상인 업종만 나옵니다.
      </p>
    </>
  )
}
