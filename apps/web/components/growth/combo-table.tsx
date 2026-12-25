"use client"

import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import { useMemo, useState } from "react"

import { Signed } from "@/components/signed"
import { SortHead } from "@/components/sort-head"
import { apart } from "@/lib/factory"

import { gapOf, meanOf, partsOf, type Axes, type Combo, type When } from "./combos"

/** The map in rows: every combination, how it did over the time chosen, and how those did that differ in one condition only. */
export function ComboTable({ combos, axes, when, name, near, lit, picked, onPick }: {
  combos: Combo[]
  axes: Axes
  when: When
  /** The time the numbers are about. */
  name: string
  near: number[][]
  lit: boolean[]
  picked: number
  onPick: (combo: number) => void
}) {
  const [by, setBy] = useState<"own" | "near">("own"), more = useMemo(() => apart(combos, axes), [combos, axes])
  const rows = combos.map((c, i) => ({ i, own: gapOf(c, when), near: near[i]!.length ? meanOf(near[i]!.map((to) => gapOf(combos[to]!, when))) : null })).filter((r) => lit[r.i]).sort((a, b) => (b[by] ?? -Infinity) - (a[by] ?? -Infinity))
  return (
    <div tabIndex={0} role="region" aria-label="조합 표" className="absolute inset-0 overflow-y-auto rounded-[inherit] outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset">
      <Table>
        <TableCaption className="sr-only">{name} 조합 {rows.length}개의 수익률이 코스피보다 얼마나 높거나 낮았는지</TableCaption>
        <TableHeader className="sticky top-0 bg-card">
          <TableRow>
            <TableHead scope="col">조합</TableHead>
            <SortHead label="코스피와의 차이" detail={name} desc={by === "own" ? true : null} onSort={() => setBy("own")} />
            <SortHead label="조건 하나만 다른" detail="조합의 평균" desc={by === "near" ? true : null} onSort={() => setBy("near")} className="max-sm:hidden" />
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map(({ i, own, near: mean }) => {
            const [signals, rest] = partsOf(combos[i]!)
            return (
              <TableRow key={i} data-state={i === picked ? "selected" : undefined}>
                <th scope="row" className="p-2 text-left whitespace-normal"><button type="button" onClick={() => onPick(i)} aria-pressed={i === picked} className="rounded-sm text-left font-medium underline-offset-4 outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring">{signals}<span className="block font-normal text-muted-foreground">{rest}</span>{more[i] && <span className="mt-0.5 block text-[0.6875rem]/snug font-normal text-pretty text-muted-foreground">{more[i]}</span>}</button></th>
                <TableCell className="text-right font-medium"><Signed value={own} points /></TableCell>
                <TableCell className="text-right max-sm:hidden">{mean === null ? <span className="text-muted-foreground">없음</span> : <Signed value={mean} points />}</TableCell>
              </TableRow>
            )
          })}
        </TableBody>
      </Table>
    </div>
  )
}
