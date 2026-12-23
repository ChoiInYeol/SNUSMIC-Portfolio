import { IconAlertTriangle } from "@tabler/icons-react"
import Link from "next/link"
import { Alert, AlertTitle } from "@workspace/ui/components/alert"

import { IndexStrip } from "@/components/live/index-strip"
import { IndustryLink } from "@/components/market/industry-link"
import { Section } from "@/components/section"
import { Signed } from "@/components/signed"
import { StockName } from "@/components/stock/stock-name"
import { Answer } from "@/components/today/answer"
import { BookToday } from "@/components/today/book-today"
import { DualStatus } from "@/components/today/dual-status"
import { StrategyTable } from "@/components/today/strategy-table"
import { WatchList } from "@/components/watch/watch-list"
import { bookStrategy, clubLabel, clubsData, ideasData, reportsData, strategyData, trendData } from "@/lib/data"
import { date, num, pct } from "@/lib/format"
import { BOOK_USDKRW, DAY_CHANGE, HELD, nextSession, PENDING, placeOf, STUCK, UNFUNDED } from "@/lib/holdings"
import { monthDay } from "@/lib/moments"
import { LIST_TEXT } from "@/lib/sizing"
import { overdue } from "@/lib/trend"

const RECENT = 6
const more = "tap-area text-xs underline-offset-4 hover:underline"

export default function Home() {
  const { portfolio: book } = strategyData
  const steady = ideasData.lists.find((l) => l.key === "steady")!
  const recent = [...reportsData.reports].filter((r) => r.date).sort((a, b) => b.date!.localeCompare(a.date!)).slice(0, RECENT)

  return (
    <>
      <Answer
        pending={PENDING} unfunded={UNFUNDED} stuck={STUCK} held={HELD} asOf={ideasData.as_of} next={nextSession("KR")} usdkrw={BOOK_USDKRW}
        book={{ name: bookStrategy.name, nav: book.nav_krw, today: DAY_CHANGE, total: book.return_pct }}
        dual={{
          title: LIST_TEXT.steady.title, decision: steady.decision, parts: steady.trend!.parts.map(({ up, next }) => ({ up, next })),
          index: { gap: steady.trend!.gap, as_of: steady.trend!.as_of, average: steady.trend!.average },
          funds: steady.items.map((i) => ({ market: i.market, ticker: i.ticker, price: i.price, weight_pct: i.weight_pct, stop: null })),
        }}
      />
      <IndexStrip asOf={monthDay(ideasData.as_of)} />

      <Section id="report-strategy" title="리포트 전략" description={`대학 투자학회 ${clubsData.clubs.length}곳의 매수 리포트 ${num(clubsData.all.reports)}건을 따라가는 두 전략입니다.`}>
        <div className="flex flex-col gap-4">
          <DualStatus />
          <BookToday
            name={bookStrategy.name} rule={`${bookStrategy.rule.split(". ")[0]}.`} held={HELD} nav={book.nav_krw} today={DAY_CHANGE} total={book.return_pct}
            parked={100 - book.stocks_weight_pct >= 1 ? `주식이 아닌 ${pct(100 - book.stocks_weight_pct, 0, false)}` : null}
            since={book.start.slice(0, 4)} asOf={monthDay(book.as_of)} usdkrw={BOOK_USDKRW}
          />
        </div>
      </Section>

      <WatchList />

      <Section id="reports" title="새 리포트" action={<Link href="/reports" className={more}>리포트 성적표</Link>}>
        <ul className="grid gap-px overflow-hidden rounded-xl border bg-border md:grid-cols-2">
          {recent.map((r) => {
            const market = r.market === "US" ? "US" : "KR", place = placeOf(market, r.ticker, r.name)
            return (
              <li key={r.id} className="flex items-center justify-between gap-3 bg-card px-4 py-2.5 text-sm">
                <span className="flex min-w-0 flex-col">
                  <span className="truncate font-medium"><StockName name={place.name} ticker={r.ticker} /></span>
                  <span className="flex flex-wrap gap-x-2 text-xs text-muted-foreground tabular-nums">{monthDay(r.date!)} {clubLabel(r.club)} <IndustryLink market={market} name={place.industry} stage={place.stage} /></span>
                </span>
                <span className="flex shrink-0 flex-col items-end text-xs text-muted-foreground">
                  {r.upside_pct != null && <span>제시 상승여력 <Signed value={r.upside_pct} className="text-sm font-semibold" /></span>}
                  {r.return_pct != null && <span>이후 <Signed value={r.return_pct} /></span>}
                </span>
              </li>
            )
          })}
        </ul>
      </Section>

      <Section id="scores" title="전략 현황" description="CAGR과 MDD는 비용을 뺀 백테스트입니다." action={<Link href="/strategy" className={more}>전체 전략</Link>}>
        {trendData.indexes.some((i) => overdue(i, ideasData.as_of)) && (
          <Alert className="mb-4">
            <IconAlertTriangle aria-hidden />
            <AlertTitle>추세 판단일이 지났지만 시장 자료가 갱신되지 않았습니다. {date(trendData.as_of)} 자료입니다.</AlertTitle>
          </Alert>
        )}
        <StrategyTable />
      </Section>
    </>
  )
}
