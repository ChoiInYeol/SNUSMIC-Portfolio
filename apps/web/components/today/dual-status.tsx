import { cn } from "@workspace/ui/lib/utils"
import Link from "next/link"

import { WaitingList } from "@/components/ideas/waiting-list"
import { GapGauge } from "@/components/today/gap-gauge"
import { ideasData } from "@/lib/data"
import { num, pct } from "@/lib/format"
import { nextSession, placeOf } from "@/lib/holdings"
import { monthDay, weekday } from "@/lib/moments"
import { LIST_TEXT, waitingText } from "@/lib/sizing"

const SHOWN = 5

/** The strategy the buy list follows: how far the index is from the line that decides, what each quarter of the money holds until when, and what comes next. */
export function DualStatus() {
  const list = ideasData.lists.find((l) => l.key === "steady")!, { trend, evidence } = list, { track } = ideasData
  if (!trend) return null
  const first = trend.parts.map((p) => p.next).sort()[0]
  const stocks = trend.up ? list.items.filter((i) => i.rs != null) : list.waiting

  return (
    <article className="rounded-xl border bg-card" aria-labelledby="dual">
      <header className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 border-b px-4 py-3 sm:px-5">
        <h3 id="dual" className="text-base font-semibold tracking-tight">{LIST_TEXT.steady.title}</h3>
        <Link href="/ideas?list=steady" className="tap-area text-xs text-muted-foreground underline-offset-4 hover:underline">몇 주 살지 계산</Link>
      </header>
      <div className="grid lg:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]">
        <div className="flex flex-col justify-between gap-6 p-4 sm:p-5">
          <GapGauge index="KOSPI" published={trend} average={trend.average} next={nextSession("KR")} decides={trend.next} />
          <section aria-label="자금 4분의 1씩의 보유와 다음 판단일" className="flex flex-col gap-2">
            <h4 className="text-xs text-muted-foreground">자금 4분의 1씩의 보유와 다음 판단일</h4>
            <ol className="grid grid-cols-4 gap-2">
              {trend.parts.map((p) => (
                <li key={p.next} className="flex flex-col gap-1.5">
                  <span aria-hidden className={cn("h-1.5 rounded-full", p.up ? "bg-primary" : "bg-chart-muted")} />
                  <span className="text-sm leading-none font-semibold">{p.up ? "주식" : "올웨더"}</span>
                  <span className={cn("text-xs tabular-nums", p.next === first ? "font-medium" : "text-muted-foreground")}>{monthDay(p.next)}({weekday(p.next)})</span>
                </li>
              ))}
            </ol>
          </section>
          <p className="text-xs/relaxed break-keep text-muted-foreground">
            {track && `공개 후 ${num(track.dates.length)}거래일 수익률 ${pct(track.rule.at(-1)!)}(코스피 ${pct(track.index.at(-1)!)}). `}
            {evidence && `${evidence.start.slice(0, 4)}년 이후 백테스트 CAGR ${pct(evidence.cagr_pct)}(코스피 ${pct(evidence.index_cagr_pct)}), MDD ${pct(evidence.mdd_pct)}.${evidence.low > 0 ? "" : " 지수를 이긴다고 입증된 것은 아닙니다."}`}
          </p>
        </div>
        <div className="flex flex-col border-t lg:border-t-0 lg:border-l">
          <WaitingList
            title={trend.up ? "보유할 종목" : "상승장이 되면 살 종목"} note={trend.up ? null : waitingText(list)}
            items={stocks.slice(0, SHOWN).map((i) => ({ market: i.market, ticker: i.ticker, price: i.price, ...placeOf(i.market, i.ticker, i.name), rs: i.rs }))}
          />
        </div>
      </div>
    </article>
  )
}
