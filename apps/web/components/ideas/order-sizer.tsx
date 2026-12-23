"use client"

import { Input } from "@workspace/ui/components/input"
import { Label } from "@workspace/ui/components/label"
import { SegmentedControl, SegmentedControlItem } from "@workspace/ui/components/segmented-control"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@workspace/ui/components/select"
import { useEffect, useRef, useState } from "react"

import { CrowdedNote } from "@/components/account/crowded-note"
import { OrderTable, type Candidate } from "@/components/ideas/order-table"
import { WaitingList, type Waiting } from "@/components/ideas/waiting-list"
import { InlineScript } from "@/components/inline-script"
import { LiveGap } from "@/components/live/live-gap"
import { LiveStamps, useFreshQuotes } from "@/components/live/live"
import { useNow } from "@/components/live/use-now"
import { byIndustry } from "@/lib/book"
import { date, num, pct } from "@/lib/format"
import type { Gap } from "@/lib/gap"
import { isOver, monthDay, openingText, weekday } from "@/lib/moments"
import type { InstrumentKey } from "@/lib/prices/instruments"
import { useQueryState } from "@/lib/query"
import { useRemembered } from "@/lib/remember"
import type { Ideas, Market } from "@/lib/schemas"
import { amountText, DEFAULT_CAPITAL, parseAmount, sized } from "@/lib/sizing"

export type SizerList = {
  key: string
  label: string
  /** What the rule says today, in a line, and what it changed when it was decided last. */
  state: string
  changes: string[]
  how: string
  exit: string
  evidence: Ideas["lists"][number]["evidence"]
  trend: (Gap & { of: InstrumentKey; name: string; average: number; next: string }) | null
  /** The session at whose open the list is bought, for a list that is bought once. */
  day: Record<Market, string> | null
  waiting: { note: string; items: Waiting[] } | null
  items: Candidate[]
}

const BASES = { now: "지금", close: "종가" } as const
const PLACE = { KR: "국내", US: "미국" } as const
const closes = (items: Candidate[]) => (["KR", "US"] as const).flatMap((market) => { const day = items.find((i) => i.market === market)?.closed; return day ? [`${PLACE[market]} ${monthDay(day)}`] : [] }).join(", ")

/** Whole shares for the reader's own amount. One list at a time: each spends all of it. */
export function OrderSizer({ lists, usdkrw, asOf, next }: { lists: SizerList[]; usdkrw: number; asOf: string; next: string }) {
  const [chosen, choose] = useQueryState("list", lists[0]!.key), list = lists.find((l) => l.key === chosen) ?? lists[0]!
  const [kept, keep] = useRemembered("va:capital", String(DEFAULT_CAPITAL)), capital = parseAmount(`${kept}원`) ?? DEFAULT_CAPITAL
  const [basis, setBasis] = useRemembered("va:basis", "now"), at = basis === "close" ? "close" : "now"
  const [typed, setTyped] = useState<string | null>(null), invalid = typed !== null && parseAmount(typed) === null
  const quotes = useFreshQuotes([...list.items.map((i) => i.ticker), "USDKRW"]), now = useNow()
  const orders = useRef<HTMLDivElement>(null)
  useEffect(() => orders.current?.removeAttribute("style"), [])

  const abroad = list.items.some((i) => i.market === "US"), rate = (at === "now" && quotes.USDKRW?.price) || usdkrw
  const rows = sized(list.items, capital, usdkrw, quotes, at)
  const spent = rows.reduce((sum, r) => sum + r.cost_krw, 0), loss = rows.reduce((sum, r) => sum + Math.max(r.loss_krw ?? 0, 0), 0)
  const markets = list.day ? [...new Set(list.items.map((i) => i.market))] : []
  const past = now !== null && markets.length > 0 && markets.every((market) => isOver(market, list.day![market], now))

  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-col gap-4 md:flex-row md:flex-wrap md:items-start md:gap-x-6">
        <div className="flex items-start gap-3">
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="capital" className="text-xs text-muted-foreground">투자금</Label>
            <Input id="capital" value={typed ?? amountText(capital)} inputMode="text" autoComplete="off" enterKeyHint="done" aria-invalid={invalid} aria-describedby="capital-help" className="w-40 text-right tabular-nums"
              onChange={(event) => { setTyped(event.target.value); const won = parseAmount(event.target.value); if (won !== null) keep(String(won)) }}
              onFocus={(event) => event.target.select()} onBlur={() => setTyped(null)} onKeyDown={(event) => event.key === "Enter" && event.currentTarget.blur()} />
            <p id="capital-help" className="text-xs text-muted-foreground" aria-live="polite">{invalid ? "10만원 이상으로 입력" : "예: 3000만, 1억 5천"}</p>
          </div>
          <div className="flex min-w-0 flex-col gap-1.5">
            <span id="basis-label" className="text-xs text-muted-foreground">가격 기준</span>
            <SegmentedControl aria-labelledby="basis-label" value={at} onValueChange={(value) => value && setBasis(String(value))}>
              {Object.entries(BASES).map(([value, label]) => <SegmentedControlItem key={value} value={value}>{label}</SegmentedControlItem>)}
            </SegmentedControl>
            <p className="text-xs text-muted-foreground tabular-nums">{at === "now" ? "다음 시가에 더 가까운 값" : `판단에 쓴 값, ${closes(list.items) || monthDay(asOf)}`}</p>
          </div>
        </div>
        <div className="flex min-w-0 flex-col gap-1.5">
          <span id="list-label" className="text-xs text-muted-foreground">선정 방식</span>
          <SegmentedControl aria-labelledby="list-label" value={list.key} onValueChange={(value) => value && choose(String(value))} className="hidden md:inline-flex">
            {lists.map((l) => <SegmentedControlItem key={l.key} value={l.key}>{l.label}</SegmentedControlItem>)}
          </SegmentedControl>
          <Select value={list.key} onValueChange={(value) => value && choose(String(value))} items={lists.map((l) => ({ value: l.key, label: l.label }))}>
            <SelectTrigger aria-labelledby="list-label" className="w-full md:hidden"><SelectValue /></SelectTrigger>
            <SelectContent>{lists.map((l) => <SelectItem key={l.key} value={l.key}>{l.label}</SelectItem>)}</SelectContent>
          </Select>
        </div>
      </div>

      <div ref={orders} id="orders" suppressHydrationWarning className="flex flex-col gap-5">
      {/* The HTML holds the first list. Where the address asks for another it stays unseen until that is read, instead of flashing and growing. */}
      <InlineScript html={`if(${JSON.stringify(lists.slice(1).map((l) => l.key))}.includes(new URLSearchParams(location.search).get("list"))){const e=document.getElementById("orders");e.style="visibility:hidden;min-height:100vh";setTimeout(()=>e.removeAttribute("style"),5000)}`} />
      <section aria-labelledby="orders-title" className="overflow-hidden rounded-xl border bg-card">
        <header className="flex flex-col gap-3 border-b px-4 py-3.5">
          <div className="flex flex-col gap-1">
            <div className="flex flex-col justify-between gap-x-4 gap-y-1 sm:flex-row sm:items-baseline">
              <h2 id="orders-title" className="text-lg font-semibold tracking-tight break-keep">{list.state}</h2>
              <LiveStamps shares={list.items} asOf={monthDay(asOf)} />
            </div>
            {list.changes.map((line) => <p key={line} className="text-sm break-keep">{line}</p>)}
            {list.trend && (
              <p className="text-xs text-muted-foreground tabular-nums">다음 판단 {monthDay(list.trend.next)}({weekday(list.trend.next)}), {list.trend.name} {list.trend.average}일선 대비 <LiveGap of={list.trend.of} published={list.trend} next={next} /></p>
            )}
            {markets.length > 0 && <p className="text-xs break-keep text-muted-foreground tabular-nums">{markets.map((market) => openingText(market, list.day![market], now)).join(", ")}{past ? "가 지난 신호입니다. 새 신호는 평일 저녁 7시쯤 나옵니다." : "에 매수합니다."}</p>}
          </div>
          {rows.length > 0 && (
            <dl className="flex flex-wrap gap-x-6 gap-y-1 text-sm tabular-nums" aria-live="polite">
              <div className="flex gap-1.5"><dt className="text-muted-foreground">매수</dt><dd className="font-semibold">{num(spent)}원</dd></div>
              <div className="flex gap-1.5"><dt className="text-muted-foreground">잔액</dt><dd className="font-semibold">{num(capital - spent)}원</dd></div>
              {loss > 0 && <div className="flex gap-1.5"><dt className="text-muted-foreground">전부 손절 시</dt><dd className="font-semibold text-down">-{num(loss)}원</dd></div>}
              {abroad && <div className="flex gap-1.5"><dt className="text-muted-foreground">환율</dt><dd>{num(rate, 1)}원</dd></div>}
            </dl>
          )}
          <CrowdedNote slices={byIndustry(list.items)} of="투자금" />
        </header>
        {rows.length > 0 && <OrderTable rows={rows} basis={at} caption={`${list.label}, ${amountText(capital)} 기준 매수 종목과 수량`} />}
        <footer className="flex flex-col gap-1.5 border-t px-4 py-3 text-xs/relaxed break-keep text-muted-foreground">
          <p>{list.exit}</p>
          {list.evidence && <p>{list.evidence.start.slice(0, 4)}년 이후 백테스트 CAGR {pct(list.evidence.cagr_pct)}(지수 {pct(list.evidence.index_cagr_pct)}), MDD {pct(list.evidence.mdd_pct)}(지수 {pct(list.evidence.index_mdd_pct)}).{list.evidence.low <= 0 && " 지수를 이긴다고 입증된 것은 아닙니다."}</p>}
          <details className="group">
            <summary className="tap-area w-fit cursor-pointer rounded-sm font-medium text-foreground outline-none select-none hover:underline focus-visible:ring-2 focus-visible:ring-ring">규칙</summary>
            <p className="mt-1.5 max-w-3xl">{list.how}{list.evidence && <>{list.evidence.made && ` ${date(list.evidence.made)}에 만든 규칙이라 그 전 성과는 참고용입니다.`} 환전 비용과 해외주식 양도세는 빠져 있어 실제 수익률은 연 1~4%p 낮을 수 있습니다.</>}</p>
          </details>
        </footer>
      </section>

      {list.waiting && <div className="overflow-hidden rounded-xl border bg-card"><WaitingList wide title="상승장이 되면 살 종목" note={list.waiting.note} items={list.waiting.items} /></div>}
      </div>
    </div>
  )
}
