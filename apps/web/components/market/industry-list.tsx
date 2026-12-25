"use client"

import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import { useRef, useState } from "react"

import { Sparkline } from "@/components/charts/sparkline"
import { IndustryLink } from "@/components/market/industry-link"
import { ShowAll } from "@/components/market/show-all"
import { SortPick } from "@/components/market/sort-pick"
import { StageMark } from "@/components/market/stage"
import { Signed } from "@/components/signed"
import { SortHead } from "@/components/sort-head"
import { num, pct } from "@/lib/format"
import { useOrder } from "@/lib/query"
import { decode, type Rotation, type RotationRow } from "@/lib/rotation"

const FIRST = 15
const hitRate = ({ calls }: RotationRow) => (calls.targets ? (calls.hits / calls.targets) * 100 : null)
const COLUMNS = [
  { key: "rs", label: "RS", head: ["RS"], order: "RS 높은 순", of: (r: RotationRow) => r.rs },
  { key: "change", label: "RS 한 달 변화", head: ["RS 변화", "한 달"], order: "RS 많이 오른 순", of: (r: RotationRow) => r.rs - r.before },
  { key: "return_1m", label: "1개월 수익률", head: ["1개월", "수익률"], order: "1개월 수익률 높은 순", of: (r: RotationRow) => r.return_1m },
  { key: "return_3m", label: "3개월 수익률", head: ["3개월", "수익률"], order: "3개월 수익률 높은 순", of: (r: RotationRow) => r.return_3m },
  { key: "breadth", label: "50일선 위 종목", head: ["50일선 위", "종목 비율"], order: "50일선 위 종목 많은 순", of: (r: RotationRow) => r.breadth },
  { key: "calls", label: "목표가 도달률", head: ["목표가 도달률", "학회 리포트"], order: "목표가 도달률 높은 순", of: hitRate },
] as const
type Key = (typeof COLUMNS)[number]["key"]

function Value({ row, of }: { row: RotationRow; of: Key }) {
  const value = COLUMNS.find((c) => c.key === of)!.of(row)
  if (value == null) return <span className="text-muted-foreground">–</span>
  if (of === "rs") return <span className="font-semibold">{num(value)}</span>
  if (of === "change") return <span className={value > 0 ? "text-up" : value < 0 ? "text-down" : "text-muted-foreground"}>{value > 0 ? "+" : value < 0 ? "-" : ""}{num(Math.abs(value))}</span>
  if (of === "breadth") return <>{pct(value, 0, false)}</>
  return of === "calls" ? <>{pct(value, 0, false)} <span className="text-muted-foreground max-md:text-[0.65rem]">{row.calls.hits}/{row.calls.targets}건</span></> : <Signed value={value} />
}

/** The map as a table: the same industries with everything the dots cannot say. */
export function IndustryList({ year }: { year: Rotation }) {
  const { key: sort, turned, press, pick } = useOrder("by", COLUMNS.map((c) => c.key), "rs"), { of } = COLUMNS.find((c) => c.key === sort)!
  const [all, setAll] = useState(false)
  const list = useRef<HTMLDivElement>(null)
  const rows = [...year.rows].sort((a, b) => {
    const x = of(a), y = of(b)
    return x == null ? (y == null ? 0 : 1) : y == null ? -1 : (turned ? x - y : y - x) || b.rs - a.rs
  }).slice(0, all ? undefined : FIRST)
  const line = (r: RotationRow) => <span className="text-primary"><Sparkline values={[...decode(r.path).slice(-52).flatMap((v) => v ?? []), r.rs]} base={50} className="w-20 md:w-24" /></span>
  return (
    <div ref={list} className="flex flex-col items-start gap-3">
      <SortPick value={sort} items={COLUMNS.map((c) => ({ value: c.key, label: c.order }))} onSort={pick} />
      <div className="hidden w-full rounded-xl border bg-card md:block">
        <Table>
          <TableCaption className="sr-only">업종별 RS와 수익률</TableCaption>
          <TableHeader>
            <TableRow>
              <TableHead scope="col">업종</TableHead><TableHead scope="col">흐름</TableHead><TableHead scope="col">최근 1년 RS</TableHead>
              {COLUMNS.map((c) => <SortHead key={c.key} label={c.head[0]} detail={c.head[1]} desc={sort === c.key ? !turned : null} onSort={() => press(c.key)} />)}
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map((r) => (
              <TableRow key={r.name}>
                <th scope="row" className="p-2 text-start font-medium"><IndustryLink market={year.market} name={r.name} /> <span className="text-[0.7rem] font-normal text-muted-foreground tabular-nums">{r.stocks}종목</span></th>
                <TableCell><StageMark stage={r.stage} /></TableCell>
                <TableCell>{line(r)}</TableCell>
                {COLUMNS.map((c) => <TableCell key={c.key} className="text-end"><Value row={r} of={c.key} /></TableCell>)}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      <ul className="flex w-full flex-col divide-y rounded-xl border bg-card md:hidden" aria-label="업종별 RS와 수익률">
        {rows.map((r) => (
          <li key={r.name} className="flex flex-col gap-2 p-3">
            <div className="flex items-baseline justify-between gap-2 text-sm font-medium"><IndustryLink market={year.market} name={r.name} /><StageMark stage={r.stage} className="text-xs font-normal" /></div>
            <div className="flex items-center gap-3">
              {line(r)}
              <dl className="grid flex-1 grid-cols-3 gap-x-2 gap-y-1.5 text-xs">
                {COLUMNS.map((c) => <div key={c.key} className="flex flex-col gap-0.5"><dt className="text-[0.65rem] text-muted-foreground">{c.label}</dt><dd className="tabular-nums"><Value row={r} of={c.key} /></dd></div>)}
              </dl>
            </div>
          </li>
        ))}
      </ul>
      {year.rows.length > FIRST && <ShowAll list={list} first={FIRST} label={`업종 ${year.rows.length}개 모두 보기`} all={all} onAll={setAll} />}
    </div>
  )
}
