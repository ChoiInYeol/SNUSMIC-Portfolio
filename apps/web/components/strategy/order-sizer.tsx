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
import { RS_TEXT } from "@/lib/rotation"
import { amountText, DEFAULT_CAPITAL, parseAmount, sized } from "@/lib/sizing"

import { CrowdedNote } from "./crowded-note"
import { OrderTable, type Candidate } from "./order-table"

const BASES = { now: "현재가", close: "종가" } as const

/** Whole shares of what the strategy holds, for the reader's own amount. `todo` is what was decided and not traded yet. */
export function OrderSizer({ items, todo, usdkrw, asOf }: { items: Candidate[]; todo: string[]; usdkrw: number; asOf: string }) {
  const [kept, keep] = useRemembered("va:capital", String(DEFAULT_CAPITAL)), capital = parseAmount(`${kept}원`) ?? DEFAULT_CAPITAL
  const [basis, setBasis] = useRemembered("va:basis", "now"), at = basis === "close" ? "close" : "now"
  const [typed, setTyped] = useState<string | null>(null), invalid = typed !== null && parseAmount(typed) === null
  const quotes = useFreshQuotes([...items.map((i) => i.ticker), "USDKRW"])
  const abroad = items.some((i) => i.market === "US"), rate = (at === "now" && quotes.USDKRW?.price) || usdkrw
  const rows = sized(items, capital, usdkrw, quotes, at), spent = rows.reduce((sum, r) => sum + r.cost_krw, 0), one = crowded(items)

  return (
    <section id="orders" aria-labelledby="orders-title" className="scroll-mt-16 overflow-hidden rounded-xl border bg-card">
      <header className="flex flex-col gap-4 border-b px-4 py-4 sm:px-5">
        <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
          <h2 id="orders-title" className="text-lg font-semibold tracking-tight">보유 종목과 수량</h2>
          <LiveStamps shares={items} asOf={monthDay(asOf)} />
        </div>
        {todo.length > 0 && <div className="flex flex-col gap-0.5 rounded-lg bg-highlight px-3 py-2.5 text-sm/relaxed text-highlight-foreground">{todo.map((line) => <p key={line}>{line}</p>)}</div>}
        <div className="flex flex-wrap items-end gap-x-6 gap-y-3">
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="capital" className="text-xs text-muted-foreground">투자금</Label>
            <Input id="capital" value={typed ?? amountText(capital)} inputMode="text" autoComplete="off" enterKeyHint="done" aria-invalid={invalid} aria-describedby="capital-help" className="w-36 text-right font-medium tabular-nums"
              onChange={(event) => { setTyped(event.target.value); const won = parseAmount(event.target.value); if (won !== null) keep(String(won)) }}
              onFocus={(event) => event.target.select()} onBlur={() => setTyped(null)} onKeyDown={(event) => event.key === "Enter" && event.currentTarget.blur()} />
          </div>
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
        <p id="capital-help" className="text-xs text-muted-foreground" aria-live="polite">{invalid ? "3000만, 1억 5천처럼 10만원 이상으로 입력해 주세요." : "3000만, 1억 5천처럼 입력해도 됩니다. 살 때 드는 비용 0.3%를 남겨 두고 계산합니다."}</p>
        {one && <CrowdedNote slice={one} />}
      </header>
      <OrderTable rows={rows} basis={at} caption={`투자금 ${amountText(capital)}으로 살 종목과 수량`} />
      <p className="border-t px-4 py-3 text-xs/relaxed text-muted-foreground sm:px-5">
        수량은 보유할 전체 수량입니다. 이미 가진 수량과 다른 만큼만 사고팝니다. 손절가는 없습니다.{items.some((i) => i.rs !== null) && ` ${RS_TEXT}`}
      </p>
    </section>
  )
}

const Sum = ({ label, children }: { label: string; children: React.ReactNode }) => (
  <div className="flex flex-col gap-1.5"><dt className="text-xs text-muted-foreground">{label}</dt><dd className="flex h-7 items-center text-sm font-semibold">{children}</dd></div>
)
