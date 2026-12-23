"use client"

import { IconArrowDown } from "@tabler/icons-react"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import { useState } from "react"

import { Signed } from "@/components/signed"

import { meanOf, nameOf, type Combo, type Period } from "./combos"

/** The map in rows: every combination with its three periods, and how the ones a single condition away did. Best first, by its own result or by theirs. */
export function ComboTable({ combos, periods, period, near, lit, picked, onPeriod, onPick }: {
  combos: Combo[]
  periods: Period[]
  period: Period
  near: number[][]
  lit: boolean[]
  picked: number | null
  onPeriod: (key: string) => void
  onPick: (combo: number) => void
}) {
  const [byNear, setByNear] = useState(false)
  const rows = combos.map((c, i) => ({ i, own: c[period.key], near: meanOf(near[i]!.map((to) => combos[to]![period.key])) })).filter((r) => lit[r.i]).sort((a, b) => (byNear ? (b.near ?? -Infinity) - (a.near ?? -Infinity) : b.own - a.own))
  const head = (key: string, name: string, on: boolean, act: () => void) => (
    <TableHead key={key} scope="col" aria-sort={on ? "descending" : undefined} className="text-right">
      <button type="button" onClick={act} className="tap-area inline-flex items-center gap-0.5 rounded-sm outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring">{on && <IconArrowDown aria-hidden className="size-3" />}{name}</button>
    </TableHead>
  )
  return (
    <div tabIndex={0} role="region" aria-label="조합 표" className="absolute inset-0 overflow-y-auto rounded-[inherit] outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset">
      <Table>
        <TableCaption className="sr-only">조합 {rows.length}개의 기간별 연 초과수익과, 조건 하나만 다른 이웃의 {period.role} 평균</TableCaption>
        <TableHeader>
          <TableRow>
            <TableHead scope="col">연 초과수익</TableHead>
            {periods.map((p) => head(p.key, p.role, !byNear && p === period, () => { setByNear(false); onPeriod(p.key) }))}
            {head("near", "이웃 평균", byNear, () => setByNear(true))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map(({ i, near: mean }) => (
            <TableRow key={i} data-state={i === picked ? "selected" : undefined}>
              <th scope="row" className="p-2 text-left font-medium whitespace-nowrap"><button type="button" onClick={() => onPick(i)} aria-pressed={i === picked} className="tap-area rounded-sm underline-offset-4 outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring">{nameOf(combos, i)}</button></th>
              {periods.map((p) => <TableCell key={p.key} className="text-right"><Signed value={combos[i]![p.key]} /></TableCell>)}
              <TableCell className="text-right">{mean == null ? <span className="text-muted-foreground">없음</span> : <><Signed value={mean} /> <span className="text-muted-foreground">({near[i]!.length})</span></>}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  )
}
