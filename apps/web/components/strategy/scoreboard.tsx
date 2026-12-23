import Link from "next/link"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"

import { ideasData, overfitData, strategyData, trendData } from "@/lib/data"
import { pct } from "@/lib/format"
import { LIST_TEXT } from "@/lib/sizing"

type Row = { name: string; href: string; since: string; cagr: number; mdd: number; index: string; indexCagr: number; low: number; high: number }

function rows(): Row[] {
  const check = (key: string) => overfitData.rules.find((r) => r.key === key)
  const trends = trendData.indexes.map((i): Row => {
    const rule = i.test.rows.find((r) => r.key === "rule")!, index = i.test.rows.find((r) => r.key === "index")!
    return { name: `${i.name} 추세`, href: `/strategy/trend#${i.key}`, since: i.test.start, cagr: rule.cagr_pct, mdd: rule.mdd_pct, index: i.name, indexCagr: index.cagr_pct, low: rule.low, high: rule.high }
  })
  const duals = ideasData.lists.flatMap((l): Row[] => {
    const e = l.key === "steady" || l.key === "KOSPI200" ? l.evidence : null
    return e ? [{ name: LIST_TEXT[l.key].title, href: `/ideas?list=${l.key}`, since: e.start, cagr: e.cagr_pct, mdd: e.mdd_pct, index: l.key === "steady" ? "코스피" : "코스피 200", indexCagr: e.index_cagr_pct, low: e.low, high: e.high }] : []
  })
  const strategies = [...strategyData.strategies].sort((a, b) => Number(b.key === strategyData.headline) - Number(a.key === strategyData.headline)).flatMap((s): Row[] => {
    const tested = check(s.key)
    return tested ? [{ name: s.name, href: "/strategy#top", since: s.in_sample.start, cagr: s.full.cagr_pct, mdd: s.full.mdd_pct, index: tested.index, indexCagr: tested.index_cagr, low: tested.bootstrap.low, high: tested.bootstrap.high }] : []
  })
  return [
    ...duals,
    ...strategies,
    ...trends,
  ]
}

/** Every rule the site recommends from, beside its own index over its own years. */
export function Scoreboard() {
  const all = rows(), proven = all.filter((r) => r.low > 0).length
  return (
    <>
      <div className="rounded-xl border">
        <Table>
          <TableCaption className="sr-only">전략별 백테스트 성과와 지수 비교</TableCaption>
          <TableHeader>
            <TableRow>
              <TableHead scope="col">전략</TableHead>
              <TableHead scope="col" className="text-right">CAGR</TableHead>
              <TableHead scope="col" className="text-right">지수 CAGR</TableHead>
              <TableHead scope="col" className="text-right">MDD</TableHead>
              <TableHead scope="col" className="text-right">초과수익 95% 구간</TableHead>
              <TableHead scope="col" className="text-right">시작</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {all.map((r) => (
              <TableRow key={r.name}>
                <th scope="row" className="p-2 text-left font-medium whitespace-nowrap"><Link href={r.href} className="tap-area underline-offset-4 hover:underline">{r.name}</Link></th>
                <TableCell className={r.cagr > r.indexCagr ? "text-right font-semibold" : "text-right"}>{pct(r.cagr)}</TableCell>
                <TableCell className="text-right whitespace-nowrap">{pct(r.indexCagr)}<span className="block text-[0.7rem] text-muted-foreground">{r.index}</span></TableCell>
                <TableCell className="text-right">{pct(r.mdd)}</TableCell>
                <TableCell className="text-right whitespace-nowrap">{pct(r.low, 0)}p ~ {pct(r.high, 0)}p</TableCell>
                <TableCell className="text-right text-muted-foreground">{r.since.slice(0, 7).replace("-", ".")}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      <p className="mt-2 text-xs/relaxed break-keep text-muted-foreground">
        {proven === 0 ? "95% 구간이 모두 0을 포함해, 지수를 이긴다고 입증된 전략은 아직 없습니다." : `95% 구간이 0보다 큰 전략은 ${all.length}개 중 ${proven}개입니다.`} 기간과 비교 지수는 전략마다 다릅니다.
      </p>
    </>
  )
}
