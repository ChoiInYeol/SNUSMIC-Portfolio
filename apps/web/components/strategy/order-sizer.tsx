"use client"

import { Input } from "@workspace/ui/components/input"
import { Label } from "@workspace/ui/components/label"
import { SegmentedControl, SegmentedControlItem } from "@workspace/ui/components/segmented-control"
import { useState } from "react"

import { LiveStamps, useFreshQuotes } from "@/components/live/live"
import { crowded } from "@/lib/book"
import { num } from "@/lib/format"
import { monthDay } from "@/lib/moments"
import { useRemembered } from "@/lib/remember"
import { amountText, DEFAULT_CAPITAL, parseAmount, sized, STRATEGY } from "@/lib/sizing"

import { CrowdedNote } from "./crowded-note"
import { OrderTable, type Candidate } from "./order-table"

const BASES = { now: "지금", close: "종가" } as const

/** Whole shares of what the strategy holds, for the reader's own amount. */
export function OrderSizer({ items, state, decision, usdkrw, asOf }: { items: Candidate[]; state: string; decision: string[]; usdkrw: number; asOf: string }) {
  const [kept, keep] = useRemembered("va:capital", String(DEFAULT_CAPITAL)), capital = parseAmount(`${kept}원`) ?? DEFAULT_CAPITAL
  const [basis, setBasis] = useRemembered("va:basis", "now"), at = basis === "close" ? "close" : "now"
  const [typed, setTyped] = useState<string | null>(null), invalid = typed !== null && parseAmount(typed) === null
  const quotes = useFreshQuotes([...items.map((i) => i.ticker), "USDKRW"])
  const abroad = items.some((i) => i.market === "US"), rate = (at === "now" && quotes.USDKRW?.price) || usdkrw
  const rows = sized(items, capital, usdkrw, quotes, at), spent = rows.reduce((sum, r) => sum + r.cost_krw, 0), one = crowded(items)

  return (
    <section id="orders" aria-labelledby="orders-title" className="scroll-mt-16 overflow-hidden rounded-xl border bg-card">
      <header className="flex flex-col gap-3 border-b px-4 py-3.5">
        <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
          <h2 id="orders-title" className="text-lg font-semibold tracking-tight">{state}</h2>
          <LiveStamps shares={items} asOf={monthDay(asOf)} />
        </div>
        {decision.map((line) => <p key={line} className="text-sm">{line}</p>)}
        <div className="flex flex-wrap items-end gap-x-6 gap-y-3">
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="capital" className="text-xs text-muted-foreground">투자금</Label>
            <Input id="capital" value={typed ?? amountText(capital)} inputMode="text" autoComplete="off" enterKeyHint="done" aria-invalid={invalid} aria-describedby="capital-help" className="w-36 text-right tabular-nums"
              onChange={(event) => { setTyped(event.target.value); const won = parseAmount(event.target.value); if (won !== null) keep(String(won)) }}
              onFocus={(event) => event.target.select()} onBlur={() => setTyped(null)} onKeyDown={(event) => event.key === "Enter" && event.currentTarget.blur()} />
          </div>
          <div className="flex flex-col gap-1.5">
            <span id="basis-label" className="text-xs text-muted-foreground">가격 기준</span>
            <SegmentedControl aria-labelledby="basis-label" value={at} onValueChange={(value) => value && setBasis(String(value))}>
              {Object.entries(BASES).map(([value, label]) => <SegmentedControlItem key={value} value={value}>{label}</SegmentedControlItem>)}
            </SegmentedControl>
          </div>
          <dl className="flex flex-wrap gap-x-5 gap-y-1 pb-1 text-sm tabular-nums" aria-live="polite">
            <div className="flex gap-1.5"><dt className="text-muted-foreground">매수</dt><dd className="font-semibold">{num(spent)}원</dd></div>
            <div className="flex gap-1.5"><dt className="text-muted-foreground">잔액</dt><dd className="font-semibold">{num(capital - spent)}원</dd></div>
            {abroad && <div className="flex gap-1.5"><dt className="text-muted-foreground">환율</dt><dd>{num(rate, 1)}원</dd></div>}
          </dl>
        </div>
        <p id="capital-help" className="text-xs text-muted-foreground" aria-live="polite">{invalid ? "10만원 이상으로 입력해 주세요." : "3000만, 1억 5천처럼 입력합니다. 매수 비용 0.3%를 반영합니다."}</p>
        {one && <CrowdedNote slice={one} of="투자금" />}
      </header>
      <OrderTable rows={rows} basis={at} caption={`${STRATEGY.name}, ${amountText(capital)} 기준 보유 종목과 수량`} />
      <p className="border-t px-4 py-3 text-xs/relaxed text-muted-foreground">{STRATEGY.exit}</p>
    </section>
  )
}
