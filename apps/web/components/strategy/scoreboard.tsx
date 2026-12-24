import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import Link from "next/link"

import { reachOf, Spread } from "@/components/charts/spread"
import { factoryData, ideasData, trendData } from "@/lib/data"
import { pct } from "@/lib/format"
import { STRATEGY } from "@/lib/sizing"

type Row = { name: string; href: string; since: string; cagr: number; mdd: number; index: string; indexCagr: number; low: number; mid: number; high: number }

function rows(): Row[] {
  const { start, cagr_pct, mdd_pct, index_cagr_pct, low, high } = ideasData.evidence
  return [
    { name: STRATEGY.name, href: "#performance", since: start, cagr: cagr_pct, mdd: mdd_pct, index: "코스피", indexCagr: index_cagr_pct, low, mid: (low + high) / 2, high },
    ...factoryData.strategies.filter((s) => s.key === "kospi200-dual").map((s): Row => (
      { name: s.name, href: "/lab/factory", since: s.start, cagr: s.all_cagr, mdd: s.all_mdd, index: "코스피 200", indexCagr: s.all_index_cagr, low: s.all_gap - s.all_error, mid: s.all_gap, high: s.all_gap + s.all_error })),
    ...trendData.indexes.map((i): Row => {
      const rule = i.test.rows.find((r) => r.key === "rule")!, index = i.test.rows.find((r) => r.key === "index")!
      return { name: `${i.name} 추세`, href: `/strategy/trend#${i.key}`, since: i.test.start, cagr: rule.cagr_pct, mdd: rule.mdd_pct, index: i.name, indexCagr: index.cagr_pct, low: rule.low, mid: rule.gap, high: rule.high }
    }),
  ]
}

/** The strategy and the simpler rules it can be compared with, each beside its own index over its own years, and how far chance could move the difference. */
export function Scoreboard() {
  const all = rows(), proven = all.filter((r) => r.low > 0).length, reach = reachOf(all.flatMap((r) => [r.low, r.high]))
  const bar = (r: Row) => <Spread low={r.low} mid={r.mid} high={r.high} reach={reach} />
  const range = (r: Row) => `${pct(r.low, 0)}p ~ ${pct(r.high, 0)}p`
  const since = (r: Row) => r.since.slice(0, 7).replace("-", ".")
  const gap = (r: Row) => <span className={r.cagr > r.indexCagr ? "font-semibold text-up" : "font-semibold text-down"}>{pct(r.cagr - r.indexCagr)}p</span>
  return (
    <>
      <div className="hidden overflow-hidden rounded-xl border md:block">
        <Table>
          <TableCaption className="sr-only">규칙별 백테스트 성과와 지수 비교</TableCaption>
          <TableHeader>
            <TableRow>
              <TableHead scope="col">규칙</TableHead>
              <TableHead scope="col" className="text-right">CAGR</TableHead>
              <TableHead scope="col" className="text-right">지수 CAGR</TableHead>
              <TableHead scope="col" className="text-right">초과수익</TableHead>
              <TableHead scope="col" className="w-1/4 ps-5">95% 구간</TableHead>
              <TableHead scope="col" className="text-right">MDD</TableHead>
              <TableHead scope="col" className="text-right">시작</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {all.map((r) => (
              <TableRow key={r.name}>
                <th scope="row" className="p-2 text-left font-medium whitespace-nowrap"><Link href={r.href} className="tap-area underline-offset-4 hover:underline">{r.name}</Link></th>
                <TableCell className="text-right">{pct(r.cagr)}</TableCell>
                <TableCell className="text-right whitespace-nowrap">{pct(r.indexCagr)}<span className="block text-[0.7rem] text-muted-foreground">{r.index}</span></TableCell>
                <TableCell className="text-right">{gap(r)}</TableCell>
                <TableCell className="ps-5">{bar(r)}<span className="block text-[0.7rem] text-muted-foreground">{range(r)}</span></TableCell>
                <TableCell className="text-right">{pct(r.mdd)}</TableCell>
                <TableCell className="text-right text-muted-foreground">{since(r)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      <ul className="divide-y overflow-hidden rounded-xl border md:hidden">
        {all.map((r) => (
          <li key={r.name} className="flex flex-col gap-1.5 px-4 py-3 text-xs tabular-nums">
            <div className="flex items-baseline justify-between gap-3">
              <Link href={r.href} className="tap-area text-sm font-medium underline-offset-4 hover:underline">{r.name}</Link>
              <span className="shrink-0 text-sm">{gap(r)}</span>
            </div>
            {bar(r)}
            <p className="flex justify-between gap-3 text-muted-foreground"><span>CAGR {pct(r.cagr)}, {r.index} {pct(r.indexCagr)}</span><span>MDD {pct(r.mdd)}</span></p>
            <p className="text-muted-foreground">95% 구간 {range(r)}, {since(r)}부터</p>
          </li>
        ))}
      </ul>
      <p className="mt-2 text-xs/relaxed text-muted-foreground">
        {proven === 0 ? "95% 구간이 모두 0을 포함해, 지수를 이긴다고 입증된 규칙은 아직 없습니다." : `95% 구간이 0보다 큰 규칙은 ${all.length}개 중 ${proven}개입니다.`} 초과수익은 연 %p이고, 기간과 비교 지수는 규칙마다 다릅니다.
      </p>
    </>
  )
}
