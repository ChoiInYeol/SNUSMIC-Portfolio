"use client"

import { SegmentedControl, SegmentedControlItem } from "@workspace/ui/components/segmented-control"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import { cn } from "@workspace/ui/lib/utils"
import { useState } from "react"

import { LineChart } from "@/components/charts/line-chart"
import { Signed } from "@/components/signed"
import { date, num, pct } from "@/lib/format"
import { POOLS, slotName, tint, type Pool } from "@/lib/lab"
import type { Lab } from "@/lib/schemas"

/** One set of shares in detail: the chosen policy's path, every policy's numbers, and all 48 combinations. */
export function SlotLab({ slots, draws, lowCost }: { slots: Lab["slots"]; draws: Lab["draws"]; lowCost: string }) {
  const [pool, setPool] = useState<Pool>("REPORTS")
  const [key, setKey] = useState(slots.REPORTS.rows[1]!.key)
  const t = slots[pool]
  const base = t.rows[0]!
  const chosen = t.rows.find((r) => r.key === key) ?? t.rows[1]!
  const index = POOLS.find((p) => p.key === pool)!.index
  const series = [
    { key: chosen.key, label: slotName(chosen), color: "var(--chart-1)", emphasis: true },
    ...(chosen === base ? [] : [{ key: base.key, label: slotName(base), color: "var(--chart-2)", emphasis: true }]),
    { key: "index", label: index, color: "var(--muted-foreground)", dash: "7 3" },
  ].map((s) => ({ ...s, values: t.lines[s.key] ?? [] }))
  const margins = [...new Set(t.grid.map((g) => g.margin))]
  const piles = [...new Set(t.grid.map((g) => g.pile))]
  const counts = [...new Set(t.grid.map((g) => g.slots))]

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <SegmentedControl aria-label="대상 종목" value={pool} onValueChange={(v) => v && setPool(v as Pool)}>
          {POOLS.map((p) => <SegmentedControlItem key={p.key} value={p.key}>{p.label}</SegmentedControlItem>)}
        </SegmentedControl>
        <p className="text-xs text-muted-foreground tabular-nums">{date(t.start)} ~ {date(t.end)}</p>
      </div>
      <div className="rounded-xl border p-4">
        <LineChart dates={t.dates} series={series} unit="times" log label={`${slotName(chosen)}의 누적 가치`} />
        <p className="mt-2 text-xs break-keep text-muted-foreground">처음 넣은 돈을 1로 본 값. 세로축은 로그라서 같은 높이가 같은 비율입니다.</p>
      </div>
      <div className="rounded-xl border">
        <Table>
          <TableCaption className="sr-only">슬롯 10개 결과. 방식을 누르면 위 그래프가 바뀝니다</TableCaption>
          <TableHeader>
            <TableRow>
              <TableHead scope="col">방식 (누르면 그래프에 표시)</TableHead>
              <TableHead scope="col" className="text-right">연복리</TableHead>
              <TableHead scope="col" className="text-right">{lowCost}</TableHead>
              <TableHead scope="col" className="text-right">최대 낙폭</TableHead>
              <TableHead scope="col" className="text-right">샤프</TableHead>
              <TableHead scope="col" className="text-right">전반 / 후반</TableHead>
              <TableHead scope="col" className="text-right">평균 종목 수</TableHead>
              <TableHead scope="col" className="text-right">최대 비중</TableHead>
              <TableHead scope="col" className="text-right">연 회전율</TableHead>
              <TableHead scope="col" className="text-right">종목을 덜어내면</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {t.rows.map((r) => (
              <TableRow key={r.key} className={cn(r.key === chosen.key && "bg-accent/50")}>
                <th scope="row" className="p-2 text-left whitespace-nowrap">
                  <button type="button" aria-pressed={r.key === chosen.key} onClick={() => setKey(r.key)}
                    className="rounded-sm font-medium underline-offset-4 outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring">{slotName(r)}</button>
                </th>
                <TableCell className="text-right"><Signed value={r.cagr_pct} /></TableCell>
                <TableCell className="text-right"><Signed value={r.low_cost_cagr_pct} /></TableCell>
                <TableCell className="text-right">{pct(r.mdd_pct)}</TableCell>
                <TableCell className="text-right">{r.sharpe.toFixed(2)}</TableCell>
                <TableCell className="text-right">{pct(r.halves_pct[0])} / {pct(r.halves_pct[1])}</TableCell>
                <TableCell className="text-right">{num(r.names, 1)}</TableCell>
                <TableCell className="text-right">{pct(r.largest_pct, 0, false)}</TableCell>
                <TableCell className="text-right">{num(r.turnover_pct)}%</TableCell>
                <TableCell className="text-right">{pct(r.shaken_pct[0], 0)} ~ {pct(r.shaken_pct[1], 0)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      <p className="max-w-3xl text-xs/relaxed break-keep text-pretty text-muted-foreground">
        종목을 덜어내면: 대상 종목의 {num(draws.left_out_pct)}%를 무작위로 빼고 {draws.n}번 다시 돌린 연복리의 10~90% 범위입니다. 넓을수록 몇 종목이 결과를 정했다는 뜻입니다.
      </p>

      <div className="mt-4 flex flex-col gap-3">
        <div className="flex flex-col gap-1">
          <h3 className="text-sm font-semibold">슬롯 수와 교체 기준을 모두 바꾸면</h3>
          <p className="max-w-3xl text-xs/relaxed break-keep text-pretty text-muted-foreground">
            {t.grid.length}가지 조합의 연복리. 붉은 칸은 {index}보다 높고 푸른 칸은 낮습니다. 가장 좋은 칸 하나에는 운이 섞여 있으니 이웃한 칸도 함께 좋은지 보세요.
          </p>
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          {piles.map((pile) => (
            <div key={pile} className="min-w-0 overflow-hidden rounded-xl border bg-card max-sm:[&_td]:px-1.5 max-sm:[&_th]:px-1.5">
              <Table>
                <TableCaption className="sr-only">{pile}: 슬롯 수와 교체 기준별 연복리</TableCaption>
                <TableHeader>
                  <TableRow>
                    <TableHead scope="col" className="text-foreground">{pile}</TableHead>
                    {margins.map((m) => <TableHead key={m} scope="col" className="text-right font-normal text-muted-foreground">{m}</TableHead>)}
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {counts.map((n) => (
                    <TableRow key={n}>
                      <th scope="row" className="p-2 text-left font-normal whitespace-nowrap text-muted-foreground">{n}칸</th>
                      {margins.map((m) => {
                        const cell = t.grid.find((g) => g.pile === pile && g.slots === n && g.margin === m)
                        return <TableCell key={m} className="text-right font-medium" style={cell && { background: tint(cell.cagr_pct - t.index.cagr_pct) }}>{pct(cell?.cagr_pct)}</TableCell>
                      })}
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
