"use client"

import { IconAlertTriangle } from "@tabler/icons-react"

import { LiveStamps } from "@/components/live/live"
import { Stages } from "@/components/live/stages"
import { Section } from "@/components/section"
import { StockName } from "@/components/stock/stock-name"
import { Notice } from "@/components/today/today"
import { date } from "@/lib/format"
import { ageOf, endedAt, isOver, lateText, monthDay, opensText } from "@/lib/moments"
import { RS_TEXT } from "@/lib/rotation"
import type { Ideas } from "@/lib/schemas"
import { groupsOf, holdsShares, isQuiet, missingText, reasonOf, weightText } from "@/lib/sizing"

import { IndexGaps, type Level } from "./index-gaps"
import { OrderSizer } from "./order-sizer"
import type { Candidate } from "./order-table"
import { Quarters } from "./quarters"
import { WaitingList, type Waiting } from "./waiting-list"

/**
 * Why the strategy holds what it holds, how many shares that is, and what comes next. Once the updates have ended, only
 * what it held last: a share count or a next decision would then be wrong.
 */
export function Now({ trend: { average, parts, next: decides }, markets, decision, items, waiting, asOf, next, usdkrw }: Pick<Ideas, "trend" | "decision" | "usdkrw"> & {
  markets: Level[]; items: Candidate[]; waiting: Waiting[]; asOf: string; /** The Korean session after `asOf`. */ next: string
}) {
  const trades = decision.filter((line) => !isQuiet(line)), held = (["KR", "US"] as const).filter((market) => holdsShares(items, market)), missing = missingText(decides, asOf)
  const todo = (now: Date | null) => {
    const opens = opensText(markets, now)
    return !trades.length || (now && isOver("KR", next, now)) ? [] : [...trades, ...(opens ? [`${opens}에 시가로 사고팝니다.`] : [])]
  }
  return (
    <Stages turns={[endedAt(next)]}>{(at, now) => ageOf(next, at) === "ended" ? (
      <Section id="now" className="mt-0" title="마지막 보유 종목" description={`${date(asOf)} 종가까지의 기록입니다. 그 뒤로는 새 판단이 없으니 매매에 쓰지 마세요.`}>
        <div className="grid items-start gap-4 lg:grid-cols-2">
          {groupsOf(items).map((group) => (
            <section key={group.key} aria-label={group.name} className="rounded-xl border bg-card">
              <h3 className="border-b px-4 py-2.5 text-sm font-semibold">{group.name} {weightText(group.weight)}</h3>
              <ul className="divide-y text-sm">
                {group.items.map((i) => (
                  <li key={i.ticker} className="flex items-baseline justify-between gap-3 px-4 py-2">
                    <span className="min-w-0"><StockName name={i.name} ticker={i.ticker} /> <span className="ms-1 text-xs text-muted-foreground">{reasonOf(i)}</span></span>
                    <span className="font-medium tabular-nums">{weightText(i.weight_pct)}</span>
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </div>
      </Section>
    ) : (
      <div className="flex flex-col gap-5">
        {missing && <Notice icon={<IconAlertTriangle aria-hidden />}>{missing}</Notice>}
        {now && ageOf(next, now) === "late" && <Notice icon={<IconAlertTriangle aria-hidden />}>{lateText(next, asOf)}</Notice>}
        <div className="grid divide-y rounded-xl border bg-card lg:grid-cols-2 lg:divide-x lg:divide-y-0">
          <section aria-labelledby="indexes" className="flex min-w-0 flex-col gap-4 p-4 sm:p-5">
            <Head id="indexes" title="지수와 100일선">지수가 100일선보다 높은 나라의 종목만 보유합니다.</Head>
            <IndexGaps markets={markets} average={average} held={held} />
          </section>
          <section aria-labelledby="days" className="flex min-w-0 flex-col gap-3 p-4 sm:p-5">
            <Head id="days" title="종목을 다시 고르는 날">자금의 4분의 1씩 다른 날에 다시 고릅니다. 그날 종가로 정하고 다음 거래일 시가에 사고팝니다.</Head>
            <Quarters parts={parts} asOf={asOf} now={now} />
          </section>
        </div>
        <OrderSizer items={items} todo={todo(now)} usdkrw={usdkrw} asOf={asOf} />
        <Section
          id="next" title="매수 대기 종목" className="mt-7" action={waiting.length > 0 && <LiveStamps shares={waiting} asOf={monthDay(asOf)} />}
          description={`조건에 맞지만 아직 보유하지 않은 종목입니다. 최근 1년 동안 많이 오른 순서이고 매일 바뀝니다.${held.length ? "" : ` ${RS_TEXT}`}`}
        >
          <div className="grid items-start gap-5 lg:grid-cols-2">
            {markets.map((state) => <WaitingList key={state.index} state={state} average={average} items={waiting.filter((w) => w.market === state.market)} />)}
          </div>
        </Section>
      </div>
    )}</Stages>
  )
}

const Head = ({ id, title, children }: { id: string; title: string; children: React.ReactNode }) => (
  <div className="flex flex-col gap-1">
    <h2 id={id} className="text-lg font-semibold tracking-tight">{title}</h2>
    <p className="text-xs/relaxed text-pretty text-muted-foreground">{children}</p>
  </div>
)
