"use client"

import { SegmentedControl, SegmentedControlItem } from "@workspace/ui/components/segmented-control"

import { LiveStamps, useFreshQuotes } from "@/components/live/live"
import { Stages } from "@/components/live/stages"
import { Trades } from "@/components/today/trades"
import { crowded } from "@/lib/book"
import { num } from "@/lib/format"
import { monthDay } from "@/lib/moments"
import { useRemembered } from "@/lib/remember"
import { RS_TEXT } from "@/lib/rotation"
import { amountText, DEFAULT_CAPITAL, parseAmount, sized } from "@/lib/sizing"
import { closingsOf, countsText, dueOf, phaseOf, turnsOf } from "@/lib/todo"

import { AmountInput } from "./amount-input"
import { CrowdedNote } from "./crowded-note"
import type { NowProps } from "./now"
import { OrderTable } from "./order-table"

const BASES = { now: "현재가", close: "종가" } as const

/** Whole shares of what a strategy holds, for the amount the reader puts into that one. The amount given for one strategy is the first offered for the other. */
export function OrderSizer({ strategy }: { strategy: NowProps }) {
  const { key, as_of, trades, trend, items, usdkrw } = strategy, byRank = !trend
  const [any, keepAny] = useRemembered("va:capital", String(DEFAULT_CAPITAL)), [kept, keep] = useRemembered(`va:capital:${key}`, any), capital = parseAmount(`${kept}원`) ?? DEFAULT_CAPITAL
  const [basis, setBasis] = useRemembered("va:basis", "now"), at = basis === "close" ? "close" : "now"
  const quotes = useFreshQuotes([...items.map((i) => i.ticker), "USDKRW"])
  const abroad = items.some((i) => i.market === "US"), rate = (at === "now" && quotes.USDKRW?.price) || usdkrw
  const rows = sized(items, capital, usdkrw, quotes, at), spent = rows.reduce((sum, r) => sum + r.cost_krw, 0), one = crowded(items)

  return (
    <section id="orders" aria-labelledby="orders-title" className="scroll-mt-16 overflow-hidden rounded-xl border bg-card">
      <header className="flex flex-col gap-4 border-b px-4 py-4 sm:px-5">
        <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
          <h2 id="orders-title" className="text-lg font-semibold tracking-tight">종목과 수량</h2>
          <LiveStamps shares={items} asOf={monthDay(as_of)} />
        </div>
        <Stages turns={closingsOf(trades)} className="empty:hidden">{(at, now) => <Trades trades={trades} at={at} now={now} />}</Stages>
        <div className="flex flex-wrap items-start gap-x-6 gap-y-3">
          <AmountInput id="capital" label="이 전략에 넣을 돈" value={capital} onValue={(won) => { keep(String(won)); keepAny(String(won)) }} />
          <div className="flex flex-col gap-1.5">
            <span id="basis-label" className="text-xs text-muted-foreground">계산에 쓸 가격</span>
            <SegmentedControl aria-labelledby="basis-label" value={at} onValueChange={(value) => value && setBasis(String(value))}>
              {Object.entries(BASES).map(([value, label]) => <SegmentedControlItem key={value} value={value}>{label}</SegmentedControlItem>)}
            </SegmentedControl>
          </div>
          <dl className="flex flex-wrap gap-x-6 gap-y-2 tabular-nums" aria-live="polite">
            <Sum label="매수 금액">{num(spent)}원</Sum>
            <Sum label="남는 금액">{num(capital - spent)}원</Sum>
            {abroad && <Sum label="1달러">{num(rate, 1)}원</Sum>}
          </dl>
        </div>
        <p className="text-xs text-muted-foreground">3000만, 1억 5천처럼 입력해도 됩니다. 살 때 드는 비용 0.3%를 남겨 두고 계산합니다.</p>
        {one && <CrowdedNote slice={one} />}
      </header>
      <OrderTable rows={rows} basis={at} byRank={byRank} caption={`투자금 ${amountText(capital)}으로 살 종목과 수량`} />
      <div className="border-t px-4 py-3 text-xs/relaxed text-muted-foreground sm:px-5">
        <Stages turns={turnsOf(strategy)}>{(at) => <p>{countsText(dueOf(trades, at).length > 0, phaseOf(strategy, at))} 손절가는 없습니다.{!byRank && items.some((i) => i.rs !== null) && ` ${RS_TEXT}`}</p>}</Stages>
      </div>
    </section>
  )
}

const Sum = ({ label, children }: { label: string; children: React.ReactNode }) => (
  <div className="flex flex-col gap-1.5"><dt className="text-xs text-muted-foreground">{label}</dt><dd className="flex h-7 items-center text-sm font-semibold">{children}</dd></div>
)
