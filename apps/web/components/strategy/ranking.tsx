import { IconAlertTriangle } from "@tabler/icons-react"
import { cn } from "@workspace/ui/lib/utils"

import { LiveDayChange, LivePrice, LiveStamps } from "@/components/live/live"
import { IndustryLink } from "@/components/market/industry-link"
import { Section } from "@/components/section"
import { Signed } from "@/components/signed"
import { StockName } from "@/components/stock/stock-name"
import { Notice } from "@/components/today/trades"
import { dayText, monthDay } from "@/lib/moments"
import { TOP3 } from "@/lib/strategies"
import { dueOf, phaseOf, UNRANKED } from "@/lib/todo"

import type { NowProps } from "./now"

const SHOWN = 10
const ROW = "grid grid-cols-[1.75rem_minmax(0,1fr)_4rem_4.5rem] items-center gap-x-3 px-4 sm:grid-cols-[2rem_minmax(0,1fr)_6rem_6rem]"

/** The strongest shares in the strategy's own order, with a line where a held one is sold. It changes every day, and only the day of the decision counts. */
export function Ranking({ strategy, at }: { strategy: NowProps; at: Date }) {
  const { as_of, next, trades, items, waiting } = strategy, phase = phaseOf(strategy, at), due = dueOf(trades, at), marks = new Map(items.map((i) => [i.ticker, "보유"]))
  for (const { sell, buy } of due) for (const [tickers, mark] of [[sell, "매도 예정"], [buy, "매수 예정"]] as const) for (const ticker of tickers) marks.set(ticker, mark)
  const rows = [...items, ...waiting].filter((i) => i.rank !== null).sort((a, b) => a.rank! - b.rank!)
  const shown = rows.filter((i, n) => n < SHOWN || marks.has(i.ticker)), gone = items.filter((i) => i.rank === null)
  if (!waiting.length) return <Section id="ranking" title="지금 순위" className="mt-7"><Notice icon={<IconAlertTriangle aria-hidden />}>{UNRANKED}</Notice></Section>
  return (
    <Section
      id="ranking" title="지금 순위" className="mt-7" action={<LiveStamps shares={shown} asOf={monthDay(as_of)} />}
      description={`S&P 500과 나스닥 100 종목을 3개월, 6개월, 9개월, 12개월 수익률의 평균이 큰 순서로 늘어놓았습니다. 순위는 매일 바뀌지만 사고파는 것은 리밸런싱일${phase === "lacking" || phase === "overdue" ? "" : `(다음은 ${dayText(next)})`}뿐입니다.`}
    >
      <div className="overflow-hidden rounded-xl border bg-card">
      <div aria-hidden className={cn(ROW, "border-b py-2 text-xs text-muted-foreground")}><span className="text-right">순위</span><span>종목</span><span className="text-right">평균 수익률</span><span className="text-right">현재가</span></div>
      <ol>
        {shown.map((s, n) => (
          <li key={s.ticker} className={cn("border-b last:border-b-0", s.rank! > TOP3.stays && "bg-muted/40")}>
            {s.rank! > TOP3.stays && (shown[n - 1]?.rank ?? 0) <= TOP3.stays && <p className="border-b bg-secondary px-4 py-1.5 text-xs text-secondary-foreground">리밸런싱일에 {TOP3.stays}위 안에 들지 못한 보유 종목은 팝니다.</p>}
            <div className={cn(ROW, "py-2.5 text-sm")}>
              <span className="text-right text-base font-semibold tabular-nums">{s.rank}<span className="sr-only">위</span></span>
              <span className="flex min-w-0 flex-col gap-0.5">
                <span className="truncate font-medium"><StockName name={s.name} ticker={s.ticker} /></span>
                <span className="flex min-w-0 items-center gap-2">
                  {marks.has(s.ticker) && <span className="shrink-0 rounded-sm bg-accent px-1.5 py-0.5 text-[0.7rem] leading-none font-semibold text-accent-foreground">{marks.get(s.ticker)}</span>}
                  {s.industry && <IndustryLink market={s.market} name={s.industry} stage={s.stage} className="w-fit max-w-full truncate text-xs text-muted-foreground" />}
                </span>
              </span>
              <span className="text-right font-semibold"><span className="sr-only">평균 수익률 </span><Signed value={s.gain_pct} digits={0} /></span>
              <span className="flex flex-col items-end leading-tight">
                <LivePrice ticker={s.ticker} market={s.market} close={s.price} />
                <LiveDayChange ticker={s.ticker} className="text-xs" />
              </span>
            </div>
          </li>
        ))}
      </ol>
      </div>
      {gone.length > 0 && <p className="mt-2 text-xs/relaxed text-muted-foreground">{gone.map((i) => i.name).join(", ")}: 지수에서 빠졌거나 시세가 없어 순위를 매기지 못했습니다. 리밸런싱일에도 그러면 팝니다.</p>}
    </Section>
  )
}
