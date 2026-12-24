import Link from "next/link"

import { Today } from "@/components/today/today"
import { VerdictWall } from "@/components/verdict-wall"
import { clubsData, ideasData, NEXT_SESSION, reportsData, shareOf } from "@/lib/data"
import { date } from "@/lib/format"
import { storiesOf } from "@/lib/report-filter"
import { industriesOf } from "@/lib/report-industries"
import { seedOf, tally, wallRows } from "@/lib/wall"

export default function Home() {
  const { decision, trend, items, as_of, usdkrw } = ideasData, wall = wallRows(reportsData.reports)
  return (
    <>
      <Today
        decision={decision} trend={trend} asOf={as_of} next={NEXT_SESSION} usdkrw={usdkrw}
        holdings={items.map(({ market, ticker, price, weight_pct }) => ({ market, ticker, price, weight_pct }))}
      />
      <VerdictWall
        heading={
          <header className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
            <div className="flex flex-col gap-1">
              <h2 className="text-xl font-bold tracking-tight sm:text-2xl">대학 투자학회 리포트 성적표</h2>
              <p className="text-xs text-muted-foreground">한 칸이 매수 리포트 한 건, 색은 발간 후 수익률입니다.</p>
            </div>
            <p className="text-xs text-muted-foreground tabular-nums">
              {date(reportsData.as_of)} 종가 기준. <Link href="/clubs" className="tap-area text-foreground underline underline-offset-4">학회 비교</Link>, <Link href="/stats" className="tap-area text-foreground underline underline-offset-4">2배 상승 종목 분석</Link>
            </p>
          </header>
        }
        seed={seedOf(wall)} stories={storiesOf(wall)} score={{ now: tally(wall, "now"), peak: tally(wall, "peak") }}
        clubs={clubsData.clubs.map((c) => ({ key: c.key, label: c.label }))} industries={industriesOf(reportsData.reports, shareOf)}
      />
    </>
  )
}
