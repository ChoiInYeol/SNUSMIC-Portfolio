import { IconAlertTriangle } from "@tabler/icons-react"
import type { Metadata } from "next"
import { Alert, AlertTitle } from "@workspace/ui/components/alert"

import { AccountSection } from "@/components/account/account-section"
import { BookSummary } from "@/components/account/book-summary"
import { ClosedTrades } from "@/components/account/closed-trades"
import { Exposure } from "@/components/account/exposure"
import { Holdings } from "@/components/account/holdings"
import { SignalRecord } from "@/components/account/signal-record"
import { LiveStamps } from "@/components/live/live"
import { PageHeader } from "@/components/page-header"
import { Section } from "@/components/section"
import { NextTrades } from "@/components/today/trade-list"
import { bookStrategy, clubLabel, navData, reportsData, shareOf, strategyData } from "@/lib/data"
import { date, pct } from "@/lib/format"
import { BOOK_USDKRW, DAY_CHANGE, HELD, PENDING } from "@/lib/holdings"
import { monthDay } from "@/lib/moments"
import { amountText } from "@/lib/sizing"
import { closedTrades, summarize } from "@/lib/trades"

export const metadata: Metadata = {
  title: "보유",
  description: "모델 포트폴리오와 모의 계좌의 보유 종목, 손절가까지의 거리, 업종 비중, 매매 내역.",
}

const FIRST = 10 // closed trades in the page itself; the rest is a file

export default function PortfolioPage() {
  const { portfolio: book, account, strategies, forward } = strategyData
  const trades = closedTrades(book.fills, reportsData.reports, (ticker) => shareOf(ticker)?.name), summary = summarize(trades)
  const idle = [book.parked_weight_pct >= 0.05 && `${book.parking_name} ${pct(book.parked_weight_pct, 1, false)}`, book.cash_weight_pct >= 0.05 && `현금 ${pct(book.cash_weight_pct, 1, false)}`].filter(Boolean)
  const asOf = monthDay(book.as_of), since = book.start.slice(0, 4)

  return (
    <>
      <PageHeader title="보유" description="실제 계좌가 아닌 모의 운용입니다." meta={<LiveStamps shares={HELD} asOf={asOf} />} />

      <Section id="portfolio" className="mt-0" title="모델 포트폴리오" description={`${bookStrategy.name} 전략을 ${since}년 ${amountText(book.initial_krw)}으로 시작한 백테스트입니다.`}>
        {book.stale && (
          <Alert className="mb-4">
            <IconAlertTriangle aria-hidden />
            <AlertTitle>{date(book.as_of)} 이후 갱신되지 않았습니다</AlertTitle>
          </Alert>
        )}
        <div className="flex flex-col gap-4">
          <BookSummary held={HELD} nav={book.nav_krw} initial={book.initial_krw} today={DAY_CHANGE} asOf={asOf} since={since} usdkrw={BOOK_USDKRW} mix={[`주식 ${pct(book.stocks_weight_pct, 0, false)}`, ...idle].join(", ")} />
          <NextTrades pending={PENDING} />
          <Holdings rows={HELD} usdkrw={BOOK_USDKRW} caption="모델 포트폴리오 보유 종목" param="sort" cards={8} />
        </div>
      </Section>

      <Section id="exposure" title="업종과 시장 비중">
        <Exposure held={HELD} parked={{ name: book.parking_name, weight: book.parked_weight_pct }} cash={book.cash_weight_pct} />
      </Section>

      {account && <AccountSection account={account} history={navData.account} strategyName={strategies.find((s) => s.key === account.strategy)?.name ?? bookStrategy.name} usdkrw={BOOK_USDKRW} />}

      {summary && (
        <Section id="trades" title="매매 내역" description={`모델 포트폴리오가 ${since}년부터 매수해 매도까지 끝낸 종목입니다.`}>
          <ClosedTrades
            first={trades.slice(0, FIRST)} summary={summary} years={[...new Set(trades.map((t) => t.sold.slice(0, 4)))]}
            clubs={[...new Set(trades.map((t) => t.club))].filter(Boolean).map((key) => ({ key, label: clubLabel(key) }))}
          />
        </Section>
      )}

      <Section id="forward" title="공개 신호 성적" description={`${date(forward.summary.first_snapshot)}부터 공개한 매수 신호를 다음 시가에 사서 팔지 않은 수익률입니다. 비용, 환율, 손절은 반영하지 않았습니다.`}>
        <SignalRecord forward={forward} />
      </Section>
    </>
  )
}
