"use client"

import { Input } from "@workspace/ui/components/input"
import { Label } from "@workspace/ui/components/label"
import { SegmentedControl, SegmentedControlItem } from "@workspace/ui/components/segmented-control"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import { useState, useSyncExternalStore } from "react"

import { Held } from "@/components/market/stage"
import { StockName } from "@/components/stock/stock-name"
import { date, num, pct, price } from "@/lib/format"
import type { Ideas } from "@/lib/schemas"
import { amountText, order, parseAmount, thin } from "@/lib/sizing"

export type SizerList = {
  key: string
  label: string
  how: string
  exit: string
  evidence: Ideas["lists"][number]["evidence"]
  waiting: { when: string; items: { ticker: string; name: string; note: string; linked: boolean }[] } | null
  items: { market: "KR" | "US"; ticker: string; name: string; price: number; stop: number | null; weight_pct: number; note: string; held: boolean; linked: boolean; traded_krw: number | null }[]
}

// "/ideas?list=steady" opens that list; the page itself stays static.
const stay = () => () => {}
const asked = () => new URLSearchParams(window.location.search).get("list")

/** Whole shares for the reader's own amount. One list at a time: each spends all of it. */
export function OrderSizer({ lists, usdkrw, initial }: { lists: SizerList[]; usdkrw: number; initial: number }) {
  const [typed, setTyped] = useState(amountText(initial))
  const [capital, setCapital] = useState(initial)
  const [chosen, setKey] = useState<string | null>(null)
  const linked = useSyncExternalStore(stay, asked, () => null)
  const list = lists.find((l) => l.key === (chosen ?? linked)) ?? lists[0]
  if (!list) return null
  const invalid = parseAmount(typed) == null
  const rows = list.items.map((i) => order(i, i.weight_pct, capital, usdkrw))
  const stops = rows.some((r) => r.stop != null)
  const spent = rows.reduce((sum, r) => sum + r.cost_krw, 0), loss = rows.reduce((sum, r) => sum + (r.loss_krw ?? 0), 0)

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-end gap-3">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="capital" className="text-xs text-muted-foreground">투자금</Label>
          <Input id="capital" value={typed} inputMode="text" autoComplete="off" aria-invalid={invalid} aria-describedby="capital-help" className="w-44 text-right tabular-nums"
            onChange={(e) => { setTyped(e.target.value); const won = parseAmount(e.target.value); if (won != null) setCapital(won) }}
            onBlur={() => setTyped(amountText(capital))} />
        </div>
        <div className="flex min-w-0 flex-col gap-1.5">
          <span id="list-label" className="text-xs text-muted-foreground">선정 방식</span>
          <SegmentedControl aria-labelledby="list-label" value={list.key} onValueChange={(v) => v && setKey(v)} className="max-w-full overflow-x-auto">
            {lists.map((l) => <SegmentedControlItem key={l.key} value={l.key}>{l.label}</SegmentedControlItem>)}
          </SegmentedControl>
        </div>
      </div>
      <p id="capital-help" className="-mt-2 text-xs text-muted-foreground" aria-live="polite">{invalid ? `10만원 이상으로 입력해 주세요. 표는 ${amountText(capital)} 기준입니다.` : "예: 3000만, 1억 5천"}</p>

      <div className="flex max-w-3xl flex-col gap-1 text-sm/relaxed break-keep text-pretty">
        <p>{list.how} {list.exit}</p>
        {list.evidence && (
          <p className="text-xs/relaxed text-muted-foreground">
            {list.evidence.start.slice(0, 4)}년 이후 백테스트: CAGR {pct(list.evidence.cagr_pct)} (지수 {pct(list.evidence.index_cagr_pct)}), MDD {pct(list.evidence.mdd_pct)} (지수 {pct(list.evidence.index_mdd_pct)}).{list.evidence.low <= 0 && " 지수를 이긴다고 입증된 것은 아닙니다."}{list.evidence.made && ` ${date(list.evidence.made)}에 만든 규칙이라 그 전 성과는 참고용입니다.`} 환전 비용과 해외주식 양도세는 빠져 있어 실제 수익률은 연 1~4%p 낮을 수 있습니다.
          </p>
        )}
      </div>

      {rows.length === 0 ? <p className="rounded-xl border p-6 text-sm text-muted-foreground">현재 매수 후보가 없습니다.</p> : (
        <>
          <div className="hidden rounded-xl border md:block">
            <Table>
              <TableCaption className="sr-only">{amountText(capital)} 기준 매수 종목과 수량</TableCaption>
              <TableHeader>
                <TableRow>
                  <TableHead scope="col">종목</TableHead>
                  <TableHead scope="col">선정 사유</TableHead>
                  <TableHead scope="col" className="text-right">수량</TableHead>
                  <TableHead scope="col" className="text-right">매수 금액</TableHead>
                  <TableHead scope="col" className="text-right">현재가</TableHead>
                  {stops && <TableHead scope="col" className="text-right">손절가</TableHead>}
                  {stops && <TableHead scope="col" className="text-right">손절 시 손실</TableHead>}
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((r) => (
                  <TableRow key={`${r.market}-${r.ticker}`}>
                    <th scope="row" className="p-2 text-left font-medium whitespace-nowrap"><StockName name={r.name} ticker={r.ticker} linked={r.linked} /> {r.held && <Held />}</th>
                    <TableCell className="text-muted-foreground">{r.note}{thin(r) && ", 거래가 적어 나눠 매수"}</TableCell>
                    <TableCell className="text-right text-base font-semibold whitespace-nowrap">{r.shares ? `${num(r.shares)}주` : <span className="text-xs font-normal text-muted-foreground">1주 미만</span>}</TableCell>
                    <TableCell className="text-right whitespace-nowrap">{r.shares ? `${num(r.cost_krw)}원` : "–"}</TableCell>
                    <TableCell className="text-right whitespace-nowrap">{price(r.price, r.market)}</TableCell>
                    {stops && <TableCell className="text-right whitespace-nowrap">{price(r.stop, r.market)}</TableCell>}
                    {stops && <TableCell className="text-right whitespace-nowrap text-down">{r.loss_krw ? `-${num(r.loss_krw)}원` : "–"}</TableCell>}
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
          <ul className="flex flex-col divide-y rounded-xl border md:hidden" aria-label={`${amountText(capital)} 기준 매수 종목과 수량`}>
            {rows.map((r) => (
              <li key={`${r.market}-${r.ticker}`} className="flex items-start justify-between gap-3 p-3 text-sm">
                <div className="flex min-w-0 flex-col gap-0.5">
                  <span className="font-medium"><StockName name={r.name} ticker={r.ticker} linked={r.linked} /> {r.held && <Held />}</span>
                  <span className="text-xs text-muted-foreground">{r.note}{thin(r) && ", 거래가 적어 나눠 매수"}</span>
                  <span className="text-xs text-muted-foreground tabular-nums">현재가 {price(r.price, r.market)}{stops && `, 손절가 ${price(r.stop, r.market)}`}</span>
                </div>
                <div className="flex shrink-0 flex-col items-end tabular-nums">
                  <span className="text-base font-semibold">{r.shares ? `${num(r.shares)}주` : <span className="text-xs font-normal text-muted-foreground">1주 미만</span>}</span>
                  {r.shares > 0 && <span className="text-xs text-muted-foreground">{num(r.cost_krw)}원</span>}
                </div>
              </li>
            ))}
          </ul>
          <p className="text-sm tabular-nums" aria-live="polite">매수 {num(spent)}원, 잔액 {num(capital - spent)}원{stops && `, 전 종목 손절 시 -${num(loss)}원`}</p>
        </>
      )}
      {list.waiting && (
        <section aria-labelledby="waiting" className="mt-2">
          <h3 id="waiting" className="text-sm font-semibold">상승장이 되면 살 종목</h3>
          <p className="mt-0.5 mb-2 text-xs text-muted-foreground">{list.waiting.when} 순위는 매일 바뀝니다.</p>
          <ol className="grid gap-px overflow-hidden rounded-xl border bg-border md:grid-cols-2">
            {list.waiting.items.map((i) => (
              <li key={i.ticker} className="flex flex-wrap items-baseline justify-between gap-x-3 bg-card px-4 py-2 text-sm">
                <span className="font-medium"><StockName name={i.name} ticker={i.ticker} linked={i.linked} /></span>
                <span className="text-xs text-muted-foreground tabular-nums">{i.note}</span>
              </li>
            ))}
          </ol>
        </section>
      )}
    </div>
  )
}
