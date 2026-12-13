"use client"

import { IconArrowDown, IconArrowUp, IconArrowsSort } from "@tabler/icons-react"
import { SegmentedControl, SegmentedControlItem } from "@workspace/ui/components/segmented-control"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import { cn } from "@workspace/ui/lib/utils"
import { useMemo, useState } from "react"

import { Signed } from "@/components/signed"
import { VerdictBadge } from "@/components/verdict-badge"
import { num, pct, ratio } from "@/lib/format"
import type { Strategy } from "@/lib/schemas"

type Key = "is" | "oos" | "cagr" | "mdd" | "dca" | "trades"

function Head({ label, column, sort, onSort }: { label: string; column: Key; sort: { key: Key; desc: boolean }; onSort: (k: Key) => void }) {
  const active = sort.key === column
  const Icon = !active ? IconArrowsSort : sort.desc ? IconArrowDown : IconArrowUp
  return (
    <TableHead scope="col" className="text-right" aria-sort={active ? (sort.desc ? "descending" : "ascending") : "none"}>
      <button type="button" onClick={() => onSort(column)} className="inline-flex items-center gap-1 rounded-sm font-medium outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring">
        {label}<Icon aria-hidden className={cn("size-3.5", !active && "opacity-40")} />
      </button>
    </TableHead>
  )
}

export function StrategyTable({ strategies, benchmarks, book }: {
  strategies: Strategy[]
  benchmarks: { key: string; label: string }[]
  book: string
}) {
  const [scope, setScope] = useState<"curated" | "all">("all")
  const [bench, setBench] = useState(benchmarks[0]?.key ?? "")
  const [sort, setSort] = useState<{ key: Key; desc: boolean }>({ key: "is", desc: true })
  const rows = useMemo(() => {
    const value: Record<Key, (s: Strategy) => number> = {
      is: (s) => s.in_sample.sharpe,
      oos: (s) => s.out_of_sample.sharpe,
      cagr: (s) => s.full.cagr_pct,
      mdd: (s) => s.full.mdd_pct,
      dca: (s) => s.vs_dca[bench] ?? 0,
      trades: (s) => s.full.trades,
    }
    return strategies
      .filter((s) => scope === "all" || s.curated)
      .sort((a, b) => (sort.desc ? -1 : 1) * (value[sort.key](a) - value[sort.key](b)))
  }, [strategies, scope, sort, bench])
  const onSort = (key: Key) => setSort((s) => (s.key === key ? { key, desc: !s.desc } : { key, desc: true }))
  const benchLabel = benchmarks.find((b) => b.key === bench)?.label ?? ""

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap gap-x-6 gap-y-3">
        <div className="flex flex-col gap-1.5">
          <span id="strategy-scope-label" className="text-xs text-muted-foreground">보기</span>
          <SegmentedControl aria-labelledby="strategy-scope-label" value={scope} onValueChange={(v) => v && setScope(v as "curated" | "all")}>
            <SegmentedControlItem value="all">전체 {strategies.length}개</SegmentedControlItem>
            <SegmentedControlItem value="curated">주요 {strategies.filter((s) => s.curated).length}개</SegmentedControlItem>
          </SegmentedControl>
        </div>
        <div className="flex max-w-full min-w-0 flex-col gap-1.5">
          <span id="strategy-bench-label" className="text-xs text-muted-foreground">적립식 비교 기준</span>
          <div className="max-w-full overflow-x-auto pb-1">
            <SegmentedControl aria-labelledby="strategy-bench-label" value={bench} onValueChange={(v) => v && setBench(String(v))}>
              {benchmarks.map((b) => <SegmentedControlItem key={b.key} value={b.key}>{b.label}</SegmentedControlItem>)}
            </SegmentedControl>
          </div>
        </div>
      </div>
      <div className="rounded-xl border">
        <Table>
          <TableCaption className="sr-only">전략별 백테스트 성과와 {benchLabel} 적립식 대비 최종 평가액</TableCaption>
          <TableHeader>
            <TableRow>
              <TableHead scope="col">전략</TableHead>
              <TableHead scope="col">판정</TableHead>
              <Head label="표본 내 샤프" column="is" sort={sort} onSort={onSort} />
              <Head label="표본 외 샤프" column="oos" sort={sort} onSort={onSort} />
              <Head label="연복리" column="cagr" sort={sort} onSort={onSort} />
              <Head label="최대 낙폭" column="mdd" sort={sort} onSort={onSort} />
              <Head label={`${benchLabel} 적립 대비`} column="dca" sort={sort} onSort={onSort} />
              <Head label="거래" column="trades" sort={sort} onSort={onSort} />
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map((s) => {
              const vs = s.vs_dca[bench]
              return (
                <TableRow key={s.key} className={cn(s.key === book && "bg-accent/40")}>
                  <th scope="row" className="max-w-80 min-w-56 p-2 text-left align-top font-medium">
                    {s.name}{s.key === book && <span className="ms-1.5 text-[0.7rem] font-normal text-muted-foreground">모델 포트폴리오</span>}
                    <span className="block text-[0.7rem] font-normal text-muted-foreground">{s.family} · {s.rule}</span>
                  </th>
                  <TableCell className="align-top"><VerdictBadge verdict={s.verdict} title={s.verdict_reason} /></TableCell>
                  <TableCell className="text-right align-top tabular-nums">{s.in_sample.sharpe.toFixed(2)}</TableCell>
                  <TableCell className="text-right align-top tabular-nums">{s.out_of_sample.sharpe.toFixed(2)}</TableCell>
                  <TableCell className="text-right align-top"><Signed value={s.full.cagr_pct} /></TableCell>
                  <TableCell className="text-right align-top tabular-nums">{pct(s.full.mdd_pct)}</TableCell>
                  <TableCell className={cn("text-right align-top tabular-nums", vs != null && vs >= 1 && "font-semibold")}>{ratio(vs)}</TableCell>
                  <TableCell className="text-right align-top tabular-nums">{num(s.full.trades)}</TableCell>
                </TableRow>
              )
            })}
          </TableBody>
        </Table>
      </div>
    </div>
  )
}
