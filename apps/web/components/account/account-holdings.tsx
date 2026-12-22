"use client"

import { Badge } from "@workspace/ui/components/badge"
import { Button } from "@workspace/ui/components/button"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import { useState } from "react"

import { Signed } from "@/components/signed"
import { StockName } from "@/components/stock/stock-name"
import { krw, num, pct, price } from "@/lib/format"
import type { Account } from "@/lib/schemas"

const FIRST = 6

/** Holdings by value: the largest few first, the rest one press away. A table from md, a card list below. */
export function AccountHoldings({ positions, asOf, linked }: { positions: Account["positions"]; asOf: string; linked: string[] }) {
  const [all, setAll] = useState(false)
  const shown = all ? positions : positions.slice(0, FIRST)
  const rest = positions.length - FIRST

  return (
    <div className="flex flex-col gap-2">
      <Table className="hidden md:table">
        <TableCaption className="sr-only">모의 계좌 보유 종목, {asOf} 종가 기준, 평가액 순</TableCaption>
        <TableHeader>
          <TableRow>
            <TableHead scope="col">종목</TableHead>
            <TableHead scope="col" className="text-right">수량</TableHead>
            <TableHead scope="col" className="text-right">현재가</TableHead>
            <TableHead scope="col" className="text-right">비중</TableHead>
            <TableHead scope="col" className="text-right">평가손익</TableHead>
            <TableHead scope="col" className="text-right">수익률</TableHead>
            <TableHead scope="col" className="text-right">손절가</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {shown.map((p) => (
            <TableRow key={`${p.market}:${p.ticker}`}>
              <TableHead scope="row" className="font-medium">
                <StockName name={p.name} ticker={p.ticker} linked={linked.includes(p.ticker)} />
                {p.exit_pending && <Badge variant="outline" className="ms-1.5">매도 대기</Badge>}
              </TableHead>
              <TableCell className="text-right">{num(p.shares)}주</TableCell>
              <TableCell className="text-right">{price(p.price, p.market)}</TableCell>
              <TableCell className="text-right">{pct(p.weight_pct, 1, false)}</TableCell>
              <TableCell className="text-right">
                <span className={p.pnl_krw > 0 ? "text-up" : p.pnl_krw < 0 ? "text-down" : undefined}>{p.pnl_krw > 0 ? "+" : ""}{krw(p.pnl_krw)}</span>
              </TableCell>
              <TableCell className="text-right"><Signed value={p.return_pct} /></TableCell>
              <TableCell className="text-right text-muted-foreground">{p.stop == null ? "–" : price(p.stop, p.market)}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>

      <ul className="flex flex-col divide-y rounded-xl border md:hidden" aria-label="모의 계좌 보유 종목">
        {shown.map((p) => (
          <li key={`${p.market}:${p.ticker}`} className="flex items-start justify-between gap-3 px-4 py-3 text-sm">
            <div className="flex min-w-0 flex-col gap-0.5">
              <span className="truncate font-medium"><StockName name={p.name} ticker={p.ticker} linked={linked.includes(p.ticker)} /></span>
              <span className="text-xs text-muted-foreground tabular-nums">
                {num(p.shares)}주 · 비중 {pct(p.weight_pct, 1, false)}{p.stop != null && ` · 손절가 ${price(p.stop, p.market)}`}
              </span>
              {p.exit_pending && <Badge variant="outline" className="self-start">매도 대기</Badge>}
            </div>
            <div className="flex shrink-0 flex-col items-end gap-0.5">
              <Signed value={p.return_pct} className="font-semibold" />
              <span className="text-xs text-muted-foreground tabular-nums">{p.pnl_krw > 0 ? "+" : ""}{krw(p.pnl_krw)}</span>
            </div>
          </li>
        ))}
      </ul>

      {rest > 0 && (
        <Button variant="ghost" size="sm" className="self-start" aria-expanded={all} onClick={() => setAll((v) => !v)}>
          {all ? "접기" : `${rest}종목 더 보기`}
        </Button>
      )}
    </div>
  )
}
