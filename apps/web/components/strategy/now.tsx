"use client"

import { IconAlertTriangle } from "@tabler/icons-react"
import { cn } from "@workspace/ui/lib/utils"

import { Stages } from "@/components/live/stages"
import { Section } from "@/components/section"
import { StockName } from "@/components/stock/stock-name"
import { Notice } from "@/components/today/today"
import { date, pct } from "@/lib/format"
import { ageOf, endedAt, monthDay, weekday } from "@/lib/moments"
import type { Ideas } from "@/lib/schemas"
import { holdsText, waitingText } from "@/lib/sizing"

import { GapGauge } from "./gap-gauge"
import { OrderSizer } from "./order-sizer"
import type { Candidate } from "./order-table"
import { WaitingList, type Waiting } from "./waiting-list"

/**
 * What the strategy holds and how many shares that is, how far the index is from the line that decides, and what comes
 * next. Once the updates have ended, only what it held last: a share count or a next decision would then be wrong.
 */
export function Now({ trend, decision, items, waiting, asOf, next, usdkrw }: Pick<Ideas, "trend" | "decision" | "usdkrw"> & {
  items: Candidate[]; waiting: Waiting[]; asOf: string; /** The Korean session after `asOf`. */ next: string
}) {
  return (
    <Stages turns={[endedAt(next)]}>{(at, now) => ageOf(next, at) === "ended" ? (
      <Section id="now" className="mt-0" title={`마지막 보유, ${holdsText(trend.parts)}`} description={`${date(asOf)} 종가까지의 기록입니다. 그 뒤로는 새 판단이 없으니 매매 안내로 쓰지 마세요.`}>
        <ul className="grid gap-x-8 rounded-xl border bg-card px-4 py-2 text-sm sm:grid-cols-2">
          {items.map((i) => (
            <li key={i.ticker} className="flex items-baseline justify-between gap-3 py-1.5">
              <span className="min-w-0 truncate"><StockName name={i.name} ticker={i.ticker} /> <span className="text-xs text-muted-foreground">{i.reason}</span></span>
              <span className="font-semibold tabular-nums">{pct(i.weight_pct, i.weight_pct % 1 ? 1 : 0, false)}</span>
            </li>
          ))}
        </ul>
      </Section>
    ) : (
      <div className="flex flex-col gap-5">
        {now && ageOf(next, now) === "late" && <Notice icon={<IconAlertTriangle aria-hidden />}>{monthDay(next)} 종가로 한 판단이 아직 올라오지 않았습니다. 아래는 {monthDay(asOf)} 기준입니다.</Notice>}
        <div className="grid items-start gap-5 lg:grid-cols-[21rem_minmax(0,1fr)]">
          <section aria-label="시장 판단" className="flex flex-col gap-6 rounded-xl border bg-card p-4 sm:p-5">
            <GapGauge index="KOSPI" published={trend} average={trend.average} decides={trend.next} />
            <Parts parts={trend.parts} />
          </section>
          <OrderSizer items={items} state={`${holdsText(trend.parts)}, ${items.length}종목`} decision={decision} usdkrw={usdkrw} asOf={asOf} />
        </div>
        {waiting.length > 0 && <div className="overflow-hidden rounded-xl border bg-card"><WaitingList title="상승장이 되면 살 종목" note={`${waitingText(trend)} 순위는 매일 바뀝니다.`} items={waiting} /></div>}
      </div>
    )}</Stages>
  )
}

/** The equal parts of the money: what each holds, and until when. */
function Parts({ parts }: { parts: Ideas["trend"]["parts"] }) {
  const first = parts.map((p) => p.next).sort()[0]
  return (
    <section aria-label="자금 4분의 1씩의 보유와 다음 판단일" className="flex flex-col gap-2">
      <h3 className="text-xs text-muted-foreground">자금 4분의 1씩의 보유와 다음 판단일</h3>
      <ol className="grid grid-cols-4 gap-2">
        {parts.map((p) => (
          <li key={p.next} className="flex flex-col gap-1.5">
            <span aria-hidden className={cn("h-1.5 rounded-full", p.up ? "bg-primary" : "bg-chart-muted")} />
            <span className="text-sm leading-none font-semibold">{p.up ? "주식" : "올웨더"}</span>
            <span className={cn("text-xs tabular-nums", p.next === first ? "font-medium" : "text-muted-foreground")}>{monthDay(p.next)}({weekday(p.next)})</span>
          </li>
        ))}
      </ol>
    </section>
  )
}
