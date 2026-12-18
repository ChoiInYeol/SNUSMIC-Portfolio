import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"

import { Signed } from "@/components/signed"
import { pct } from "@/lib/format"
import { cagrOf, NO_SWAP, POOLS, tint } from "@/lib/lab"
import type { Lab } from "@/lib/schemas"

/** The breakout rule in each set of shares, beside the plain slot rule and the index, whether it won or not. */
export function BreakoutTest({ slots, draws }: { slots: Lab["slots"]; draws: Lab["draws"] }) {
  const rows = POOLS.map((p) => {
    const t = slots[p.key]
    return { ...p, b: t.breakout, plain: cagrOf(t, "한 종목 한 칸", NO_SWAP), bench: t.index.cagr_pct }
  })
  return (
    <div className="flex flex-col gap-2">
      <div className="hidden overflow-hidden rounded-xl border bg-card md:block">
        <Table>
          <TableCaption className="sr-only">돌파 매수 규칙의 연복리를 기존 규칙, 지수와 비교</TableCaption>
          <TableHeader>
            <TableRow>
              <TableHead scope="col">종목 목록</TableHead>
              <TableHead scope="col" className="text-right">돌파 매수</TableHead>
              <TableHead scope="col" className="text-right">기존 규칙</TableHead>
              <TableHead scope="col" className="text-right">지수</TableHead>
              <TableHead scope="col" className="text-right">최대 낙폭</TableHead>
              <TableHead scope="col" className="text-right">앞 절반, 뒤 절반</TableHead>
              <TableHead scope="col" className="text-right">평균 보유</TableHead>
              <TableHead scope="col" className="text-right">종목 {draws.left_out_pct}%를 빼고 {draws.n}번</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map((r) => (
              <TableRow key={r.key}>
                <th scope="row" className="p-2 text-left font-medium">{r.label}<span className="block text-[0.7rem] font-normal text-muted-foreground">지수 {r.index}</span></th>
                <TableCell className="text-right text-base font-semibold" style={{ background: tint(r.b.cagr_pct - r.bench) }}>{pct(r.b.cagr_pct)}</TableCell>
                <TableCell className="text-right">{pct(r.plain)}</TableCell>
                <TableCell className="text-right">{pct(r.bench)}</TableCell>
                <TableCell className="text-right"><Signed value={r.b.mdd_pct} digits={0} /></TableCell>
                <TableCell className="text-right">{pct(r.b.halves_pct[0])}, {pct(r.b.halves_pct[1])}</TableCell>
                <TableCell className="text-right">{r.b.names.toFixed(1)}종목</TableCell>
                <TableCell className="text-right">
                  {pct(r.b.shaken_pct[0])} ~ {pct(r.b.shaken_pct[1])}
                  <span className="block text-[0.7rem] text-muted-foreground">기존 규칙보다 높음 {r.b.wins}번</span>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      <ul className="flex flex-col divide-y rounded-xl border bg-card md:hidden" aria-label="돌파 매수 규칙의 결과">
        {rows.map((r) => (
          <li key={r.key} className="flex flex-col gap-1.5 p-3 text-sm">
            <div className="flex items-baseline justify-between gap-2">
              <span className="font-medium">{r.label}</span>
              <span className="rounded-sm px-1.5 text-base font-semibold tabular-nums" style={{ background: tint(r.b.cagr_pct - r.bench) }}>{pct(r.b.cagr_pct)}</span>
            </div>
            <div className="flex flex-wrap gap-x-3 gap-y-1 text-xs text-muted-foreground tabular-nums">
              <span>기존 규칙 {pct(r.plain)}</span>
              <span>지수 {pct(r.bench)}</span>
              <span>최대 낙폭 {pct(r.b.mdd_pct, 0)}</span>
              <span>앞 절반 {pct(r.b.halves_pct[0])}, 뒤 절반 {pct(r.b.halves_pct[1])}</span>
              <span>종목을 빼고 {draws.n}번: {pct(r.b.shaken_pct[0])} ~ {pct(r.b.shaken_pct[1])}, 기존보다 높음 {r.b.wins}번</span>
            </div>
          </li>
        ))}
      </ul>
    </div>
  )
}
