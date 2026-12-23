import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import Link from "next/link"

import { LiveGap } from "@/components/live/live-gap"
import { bookStrategy, ideasData, overfitData, strategyData } from "@/lib/data"
import { num, pct } from "@/lib/format"
import type { Gap } from "@/lib/gap"
import { nextSession } from "@/lib/holdings"
import { monthDay, weekday } from "@/lib/moments"
import type { InstrumentKey } from "@/lib/prices/instruments"
import { LIST_INDEX, LIST_TEXT } from "@/lib/sizing"

type Row = {
  name: string; list: string; holds: string; next: string
  index: { name: string; of: InstrumentKey; average: number; published: Gap } | null
  cagr: number; mdd: number; indexName: string; indexCagr: number; low: number
}

function rows(): Row[] {
  const lists = ideasData.lists.flatMap((l): Row[] => {
    if (l.key === "signal" || !l.trend || !l.evidence) return []
    const { trend: t, evidence: e } = l, up = t.parts.filter((p) => p.up).length
    return [{
      name: LIST_TEXT[l.key].title, list: l.key, holds: !t.up ? "올웨더" : up < t.parts.length ? `주식 ${t.parts.length}분의 ${up}` : "주식", next: `${monthDay(t.next)}(${weekday(t.next)})`,
      index: { ...LIST_INDEX[l.key], average: t.average, published: { gap: t.gap, as_of: t.as_of } },
      cagr: e.cagr_pct, mdd: e.mdd_pct, indexName: LIST_INDEX[l.key].name, indexCagr: e.index_cagr_pct, low: e.low,
    }]
  })
  const tested = overfitData.rules.find((r) => r.key === bookStrategy.key)
  const book: Row[] = tested ? [{
    name: bookStrategy.name, list: "follow", holds: `${num(strategyData.portfolio.positions.length)}종목`, next: "매일", index: null,
    cagr: bookStrategy.full.cagr_pct, mdd: bookStrategy.full.mdd_pct, indexName: tested.index, indexCagr: tested.index_cagr, low: tested.bootstrap.low,
  }] : []
  return [...lists.slice(0, 1), ...book, ...lists.slice(1)]
}

const Name = ({ row }: { row: Row }) => <Link href={`/ideas?list=${row.list}`} className="tap-area underline-offset-4 hover:underline">{row.name}</Link>
const Distance = ({ index }: { index: NonNullable<Row["index"]> }) => <><LiveGap of={index.of} published={index.published} next={nextSession("KR")} className="font-semibold" /> <span className="text-muted-foreground">{index.name} {index.average}일선</span></>

/** The strategies a reader can follow: what each holds, how near it is to changing, and what its backtest made beside the index. */
export function StrategyTable() {
  const all = rows(), proven = all.filter((r) => r.low > 0).length
  return (
    <>
      <div className="hidden rounded-xl border md:block">
        <Table>
          <TableCaption className="sr-only">전략별 현재 보유와 백테스트 성과</TableCaption>
          <TableHeader>
            <TableRow>
              <TableHead scope="col">전략</TableHead>
              <TableHead scope="col">현재 보유</TableHead>
              <TableHead scope="col">이동평균 대비</TableHead>
              <TableHead scope="col">다음 판단</TableHead>
              <TableHead scope="col" className="text-right">CAGR</TableHead>
              <TableHead scope="col" className="text-right">지수 CAGR</TableHead>
              <TableHead scope="col" className="text-right">MDD</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {all.map((r) => (
              <TableRow key={r.name}>
                <th scope="row" className="p-2 text-left font-medium whitespace-nowrap"><Name row={r} /></th>
                <TableCell>{r.holds}</TableCell>
                <TableCell>{r.index ? <Distance index={r.index} /> : <span className="text-muted-foreground">–</span>}</TableCell>
                <TableCell className="tabular-nums">{r.next}</TableCell>
                <TableCell className="text-right font-semibold">{pct(r.cagr)}</TableCell>
                <TableCell className="text-right"><span className="text-muted-foreground">{r.indexName}</span> {pct(r.indexCagr)}</TableCell>
                <TableCell className="text-right">{pct(r.mdd)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      <ul className="flex flex-col divide-y rounded-xl border md:hidden" aria-label="전략별 현재 보유와 백테스트 성과">
        {all.map((r) => (
          <li key={r.name} className="flex flex-col gap-1 px-4 py-3 text-xs text-muted-foreground">
            <div className="flex items-baseline justify-between gap-3 text-sm text-foreground"><span className="font-medium"><Name row={r} /></span><span className="shrink-0 font-semibold">{r.holds}</span></div>
            {r.index && <div className="flex justify-between gap-3"><span><Distance index={r.index} /></span><span className="shrink-0 tabular-nums">다음 판단 {r.next}</span></div>}
            <p className="tabular-nums">CAGR <span className="font-semibold text-foreground">{pct(r.cagr)}</span> ({r.indexName} {pct(r.indexCagr)}), MDD {pct(r.mdd)}</p>
          </li>
        ))}
      </ul>
      <p className="mt-2 text-xs/relaxed break-keep text-muted-foreground">
        {proven === 0 ? "지수를 이긴다고 입증된 전략은 아직 없습니다." : `지수를 이긴다고 입증된 전략은 ${all.length}개 중 ${proven}개입니다.`} 기간과 비교 지수는 전략마다 다릅니다.
      </p>
    </>
  )
}
