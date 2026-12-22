"use client"

import { Input } from "@workspace/ui/components/input"
import { Label } from "@workspace/ui/components/label"
import { SegmentedControl, SegmentedControlItem } from "@workspace/ui/components/segmented-control"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import { useState } from "react"

import { Held } from "@/components/market/stage"
import { StockName } from "@/components/stock/stock-name"
import { num, pct, price } from "@/lib/format"
import type { Ideas } from "@/lib/schemas"
import { amountText, order, parseAmount } from "@/lib/sizing"

export type SizerList = {
  key: string
  label: string
  how: string
  exit: string
  evidence: Ideas["lists"][number]["evidence"]
  items: { market: "KR" | "US"; ticker: string; name: string; price: number; stop: number | null; weight_pct: number; note: string; held: boolean; linked: boolean }[]
}

/** Whole shares for the reader's own amount. One list at a time: each spends all of it. */
export function OrderSizer({ lists, usdkrw, initial }: { lists: SizerList[]; usdkrw: number; initial: number }) {
  const [typed, setTyped] = useState(amountText(initial))
  const [capital, setCapital] = useState(initial)
  const [key, setKey] = useState(lists[0]?.key ?? "")
  const list = lists.find((l) => l.key === key) ?? lists[0]
  if (!list) return null
  const invalid = parseAmount(typed) == null
  const rows = list.items.map((i) => order(i, i.weight_pct, capital, usdkrw))
  const spent = rows.reduce((sum, r) => sum + r.cost_krw, 0), loss = rows.reduce((sum, r) => sum + (r.loss_krw ?? 0), 0)

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-end gap-3">
        <div className="flex flex-col gap-1.5">
          <Label htmlFor="capital" className="text-xs text-muted-foreground">투자할 금액</Label>
          <Input id="capital" value={typed} inputMode="text" autoComplete="off" aria-invalid={invalid} aria-describedby="capital-help" className="w-44 text-right tabular-nums"
            onChange={(e) => { setTyped(e.target.value); const won = parseAmount(e.target.value); if (won != null) setCapital(won) }}
            onBlur={() => setTyped(amountText(capital))} />
        </div>
        <div className="flex min-w-0 flex-col gap-1.5">
          <span id="list-label" className="text-xs text-muted-foreground">고르는 방법</span>
          <SegmentedControl aria-labelledby="list-label" value={list.key} onValueChange={(v) => v && setKey(v)} className="max-w-full overflow-x-auto">
            {lists.map((l) => <SegmentedControlItem key={l.key} value={l.key}>{l.label}</SegmentedControlItem>)}
          </SegmentedControl>
        </div>
      </div>
      <p id="capital-help" className="-mt-2 text-xs text-muted-foreground" aria-live="polite">{invalid ? `3000만, 1억 5천처럼 써 주세요. 지금은 ${amountText(capital)}으로 계산했습니다.` : "3000만, 1억 5천처럼 쓰면 됩니다."}</p>

      <div className="flex max-w-3xl flex-col gap-1 text-sm/relaxed break-keep text-pretty">
        <p>{list.how} {list.exit}</p>
        {list.evidence && (
          <p className="text-xs/relaxed text-muted-foreground">
            같은 규칙의 {list.evidence.start.slice(0, 4)}년부터 백테스트는 연 {pct(list.evidence.cagr_pct)}로 지수 {pct(list.evidence.index_cagr_pct)}보다 높았지만, 최대 낙폭도 {pct(list.evidence.mdd_pct)}로 지수 {pct(list.evidence.index_mdd_pct)}보다 컸습니다.
            {list.key === "us" && " 지금 큰 회사들만으로 시험해 실제보다 좋게 나온 값입니다."}
          </p>
        )}
      </div>

      {rows.length === 0 ? <p className="rounded-xl border p-6 text-sm text-muted-foreground">지금 이 방법으로 살 종목이 없습니다.</p> : (
        <>
          <div className="hidden rounded-xl border md:block">
            <Table>
              <TableCaption className="sr-only">{amountText(capital)}으로 살 종목과 주수</TableCaption>
              <TableHeader>
                <TableRow>
                  <TableHead scope="col">종목</TableHead>
                  <TableHead scope="col">이유</TableHead>
                  <TableHead scope="col" className="text-right">몇 주</TableHead>
                  <TableHead scope="col" className="text-right">금액</TableHead>
                  <TableHead scope="col" className="text-right">현재가</TableHead>
                  <TableHead scope="col" className="text-right">손절가</TableHead>
                  <TableHead scope="col" className="text-right">손절하면</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((r) => (
                  <TableRow key={`${r.market}-${r.ticker}`}>
                    <th scope="row" className="p-2 text-left font-medium whitespace-nowrap"><StockName name={r.name} ticker={r.ticker} linked={r.linked} /> {r.held && <Held />}</th>
                    <TableCell className="text-muted-foreground">{r.note}</TableCell>
                    <TableCell className="text-right text-base font-semibold whitespace-nowrap">{r.shares ? `${num(r.shares)}주` : <span className="text-xs font-normal text-muted-foreground">1주보다 작음</span>}</TableCell>
                    <TableCell className="text-right whitespace-nowrap">{r.shares ? `${num(r.cost_krw)}원` : "–"}</TableCell>
                    <TableCell className="text-right whitespace-nowrap">{price(r.price, r.market)}</TableCell>
                    <TableCell className="text-right whitespace-nowrap">{price(r.stop, r.market)}</TableCell>
                    <TableCell className="text-right whitespace-nowrap text-down">{r.loss_krw ? `-${num(r.loss_krw)}원` : "–"}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          </div>
          <ul className="flex flex-col divide-y rounded-xl border md:hidden" aria-label={`${amountText(capital)}으로 살 종목과 주수`}>
            {rows.map((r) => (
              <li key={`${r.market}-${r.ticker}`} className="flex items-start justify-between gap-3 p-3 text-sm">
                <div className="flex min-w-0 flex-col gap-0.5">
                  <span className="font-medium"><StockName name={r.name} ticker={r.ticker} linked={r.linked} /> {r.held && <Held />}</span>
                  <span className="text-xs text-muted-foreground">{r.note}</span>
                  <span className="text-xs text-muted-foreground tabular-nums">지금 {price(r.price, r.market)}, 손절 {price(r.stop, r.market)}</span>
                </div>
                <div className="flex shrink-0 flex-col items-end tabular-nums">
                  <span className="text-base font-semibold">{r.shares ? `${num(r.shares)}주` : <span className="text-xs font-normal text-muted-foreground">1주보다 작음</span>}</span>
                  {r.shares > 0 && <span className="text-xs text-muted-foreground">{num(r.cost_krw)}원</span>}
                </div>
              </li>
            ))}
          </ul>
          <p className="text-sm tabular-nums" aria-live="polite">합계 {num(spent)}원, 남는 돈 {num(capital - spent)}원. 모두 손절가에 팔면 {num(loss)}원을 잃습니다.</p>
        </>
      )}
    </div>
  )
}
