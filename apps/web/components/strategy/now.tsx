"use client"

import { IconAlertTriangle } from "@tabler/icons-react"

import { LiveStamps } from "@/components/live/live"
import { Stages } from "@/components/live/stages"
import { Section } from "@/components/section"
import { StockName } from "@/components/stock/stock-name"
import { Notice } from "@/components/today/trades"
import type { Candidate, FollowedStrategy } from "@/lib/data"
import { date } from "@/lib/format"
import { endedAt, monthDay } from "@/lib/moments"
import { RS_TEXT } from "@/lib/rotation"
import type { Ideas, Trend } from "@/lib/schemas"
import { groupsOf, holdsShares, reasonOf, weightText } from "@/lib/sizing"
import { phaseOf, slippedText, turnsOf, UNRANKED, warningOf } from "@/lib/todo"

import { IndexGaps } from "./index-gaps"
import { OrderSizer } from "./order-sizer"
import { Quarters } from "./quarters"
import { Ranking } from "./ranking"
import { Returns } from "./returns"
import { WaitingList } from "./waiting-list"

/** `published`: the close of its first published decision. */
export type NowProps = Pick<FollowedStrategy, "key" | "market" | "as_of" | "next" | "trades" | "trend" | "signal" | "leaving" | "sold"> & Pick<Ideas, "indices" | "usdkrw"> & { items: Candidate[]; waiting: Candidate[]; published: string }

/**
 * What a strategy holds, how many shares that is, and what comes next. Once the updates have ended, only what it held
 * last: a share count or a next decision would then be wrong.
 */
export function Now({ strategy }: { strategy: NowProps }) {
  const { as_of, trend, items, waiting, indices } = strategy, slipped = slippedText(strategy)
  return (
    <Stages turns={[endedAt(strategy)]}>{(at, now) => phaseOf(strategy, at) === "ended" ? <LastHeld items={items} asOf={as_of} /> : (
      <div className="flex flex-col gap-5">
        <Stages turns={turnsOf(strategy)} className="empty:hidden">{(at) => {
          const warning = warningOf(strategy, phaseOf(strategy, at))
          return warning && <Notice icon={<IconAlertTriangle aria-hidden />}>{warning}</Notice>
        }}</Stages>
        {slipped && <Notice icon={<IconAlertTriangle aria-hidden />}>{slipped}</Notice>}
        {trend && <WhereItStands trend={trend} indices={indices} items={items} asOf={as_of} now={now} />}
        <OrderSizer strategy={strategy} />
        <Returns strategy={strategy} />
        {trend ? <NextByCountry trend={trend} items={items} waiting={waiting} asOf={as_of} /> : <Ranking strategy={strategy} at={at} />}
      </div>
    )}</Stages>
  )
}

const held = (items: Candidate[]) => (["KR", "US"] as const).filter((market) => holdsShares(items, market))

function WhereItStands({ trend: { average, markets, parts }, indices, items, asOf, now }: { trend: Trend; indices: Ideas["indices"]; items: Candidate[]; asOf: string; now: Date | null }) {
  return (
    <div className="grid divide-y rounded-xl border bg-card lg:grid-cols-2 lg:divide-x lg:divide-y-0">
      <section aria-labelledby="indexes" className="flex min-w-0 flex-col gap-4 p-4 sm:p-5">
        <Head id="indexes" title={`지수와 ${average}일선`}>지수가 {average}일선보다 높은 나라의 종목만 보유합니다.</Head>
        <IndexGaps markets={markets.map((m) => ({ ...m, close: indices[m.index][1].close }))} average={average} held={held(items)} />
      </section>
      <section aria-labelledby="days" className="flex min-w-0 flex-col gap-3 p-4 sm:p-5">
        <Head id="days" title="종목을 다시 고르는 날">자금의 {parts.length}분의 1씩 다른 날에 다시 고릅니다. 그날 종가로 정하고 다음 거래일 시가에 사고팝니다.</Head>
        <Quarters parts={parts} asOf={asOf} now={now} />
      </section>
    </div>
  )
}

function NextByCountry({ trend: { average, markets }, items, waiting, asOf }: { trend: Trend; items: Candidate[]; waiting: Candidate[]; asOf: string }) {
  return (
    <Section
      id="next" title="매수 대기 종목" className="mt-7" action={waiting.length > 0 && <LiveStamps shares={waiting} asOf={monthDay(asOf)} />}
      description={`조건에 맞지만 아직 보유하지 않은 종목입니다. 최근 3~12개월 수익률이 높은 순서이고 매일 바뀝니다.${held(items).length ? "" : ` ${RS_TEXT}`}`}
    >
      {waiting.length > 0 ? (
        <div className="grid items-start gap-5 lg:grid-cols-2">
          {markets.map((state) => <WaitingList key={state.index} state={state} average={average} items={waiting.filter((w) => w.market === state.market)} />)}
        </div>
      ) : <Notice icon={<IconAlertTriangle aria-hidden />}>{UNRANKED}</Notice>}
    </Section>
  )
}

function LastHeld({ items, asOf }: { items: Candidate[]; asOf: string }) {
  return (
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
  )
}

const Head = ({ id, title, children }: { id: string; title: string; children: React.ReactNode }) => (
  <div className="flex flex-col gap-1">
    <h2 id={id} className="text-lg font-semibold tracking-tight">{title}</h2>
    <p className="text-xs/relaxed text-pretty text-muted-foreground">{children}</p>
  </div>
)
