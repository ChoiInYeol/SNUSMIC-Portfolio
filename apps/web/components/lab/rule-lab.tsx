"use client"

import { SegmentedControl, SegmentedControlItem } from "@workspace/ui/components/segmented-control"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import { cn } from "@workspace/ui/lib/utils"
import { useState } from "react"

import { Dropped } from "@/components/lab/dropped"
import { LineChart } from "@/components/charts/line-chart"
import { Signed } from "@/components/signed"
import { date, num, pct } from "@/lib/format"
import type { Lab, Market } from "@/lib/schemas"

/** Monthly portfolios picked by relative strength that beat the index, against holding the whole list equally. */
export function RuleLab({ rules, lowCost }: { rules: Lab["rules"]; lowCost: string }) {
  const [market, setMarket] = useState<Market>("KR")
  const [key, setKey] = useState("trend")
  const t = rules[market]
  const row = (k: string) => t.rows.find((r) => r.key === k)
  const chosen = row(key) ?? t.rows[0]!
  const series = [...new Set([chosen.key, "equal", "index"])].flatMap((k) => {
    const r = row(k)
    if (!r) return []
    const look = k === "index" ? { color: "var(--muted-foreground)", dash: "7 3" }
      : k === "equal" ? { color: "var(--chart-2)", emphasis: true } : { color: "var(--chart-1)", emphasis: true }
    return [{ key: k, label: r.name, values: t.lines[k] ?? [], ...look }]
  })

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <SegmentedControl aria-label="시장" value={market} onValueChange={(v) => v && setMarket(v as Market)}>
          <SegmentedControlItem value="KR">국내 대형</SegmentedControlItem>
          <SegmentedControlItem value="US">미국 대형</SegmentedControlItem>
        </SegmentedControl>
        <p className="text-xs text-muted-foreground tabular-nums">{date(t.start)} ~ {date(t.end)}</p>
      </div>
      <div className="rounded-xl border p-4">
        <LineChart dates={t.dates} series={series} unit="times" log label={`${chosen.name}의 누적 가치`} />
        <p className="mt-2 text-xs break-keep text-muted-foreground">처음 넣은 돈을 1로 본 값. 세로축은 로그라서 같은 높이가 같은 비율입니다.</p>
      </div>
      <div className="rounded-xl border">
        <Table>
          <TableCaption className="sr-only">규칙별 결과. 규칙을 누르면 위 그래프가 바뀝니다</TableCaption>
          <TableHeader>
            <TableRow>
              <TableHead scope="col">규칙 (누르면 그래프에 표시)</TableHead>
              <TableHead scope="col" className="text-right">연복리</TableHead>
              <TableHead scope="col" className="text-right">{lowCost}</TableHead>
              <TableHead scope="col" className="text-right">최대 낙폭</TableHead>
              <TableHead scope="col" className="text-right">샤프</TableHead>
              <TableHead scope="col" className="text-right">균등 대비 월평균</TableHead>
              <TableHead scope="col" className="text-right">t값</TableHead>
              <TableHead scope="col" className="text-right">균등을 이긴 해</TableHead>
              <TableHead scope="col" className="text-right">연 회전율</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {t.rows.map((r) => {
              const base = r.key === "equal"
              return (
                <TableRow key={r.key} className={cn(r.key === chosen.key && "bg-accent/50")}>
                  <th scope="row" className="max-w-72 min-w-52 p-2 text-left align-top">
                    <button type="button" aria-pressed={r.key === chosen.key} onClick={() => setKey(r.key)}
                      className="tap-area rounded-sm font-medium underline-offset-4 outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring">{r.name}</button>
                    <span className="block text-[0.7rem] font-normal text-muted-foreground">{r.rule}</span>
                  </th>
                  <TableCell className="text-right align-top"><Signed value={r.cagr_pct} /></TableCell>
                  <TableCell className="text-right align-top"><Signed value={r.low_cost_cagr_pct} /></TableCell>
                  <TableCell className="text-right align-top">{pct(r.mdd_pct)}</TableCell>
                  <TableCell className="text-right align-top">{r.sharpe.toFixed(2)}</TableCell>
                  <TableCell className="text-right align-top">{base ? "–" : <><Signed value={r.gap_month_pct} digits={2} />p</>}</TableCell>
                  <TableCell className={cn("text-right align-top", Math.abs(r.t ?? 0) >= 2 && "font-semibold")}>{num(r.t, 1)}</TableCell>
                  <TableCell className="text-right align-top">{base ? "–" : `${r.beat_years[0]}/${r.beat_years[1]}`}</TableCell>
                  <TableCell className="text-right align-top">{num(r.turnover_pct)}%</TableCell>
                </TableRow>
              )
            })}
          </TableBody>
        </Table>
      </div>
      <Dropped items={t.dropped} />
    </div>
  )
}
