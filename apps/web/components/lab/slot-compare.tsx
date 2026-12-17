import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"

import { Signed } from "@/components/signed"
import { beating, NO_SWAP, PILE_TEXT, POOLS, slotName, tint } from "@/lib/lab"
import { pct } from "@/lib/format"
import type { Lab } from "@/lib/schemas"

/** The ways of filling the slots that beat the index somewhere, in each set of shares. */
export function SlotCompare({ slots }: { slots: Lab["slots"] }) {
  const all = POOLS.flatMap((p) => slots[p.key].rows)
  const ways = all.filter((r, i) => all.findIndex((x) => x.key === r.key) === i)
  return (
    <div className="flex flex-col gap-2">
      <div className="overflow-hidden rounded-xl border bg-card">
        <Table>
          <TableCaption className="sr-only">슬롯을 나누는 방식별 연복리와 최대 낙폭, 지수와 비교</TableCaption>
          <TableHeader>
            <TableRow>
              <TableHead scope="col"><span className="hidden sm:inline">슬롯 10개를 채우는 </span>방식</TableHead>
              {POOLS.map((p) => <TableHead key={p.key} scope="col" className="w-1/5 text-right">{p.label}</TableHead>)}
            </TableRow>
          </TableHeader>
          <TableBody>
            {ways.map((way) => (
              <TableRow key={way.key}>
                <th scope="row" className="p-2 text-left font-medium sm:text-sm">
                  <span className="hidden sm:inline">{slotName(way)}</span>
                  <span className="sm:hidden">{way.pile}<span className="block text-[0.7rem] font-normal text-muted-foreground">{way.margin === NO_SWAP ? way.margin : `${way.margin} 교체`}</span></span>
                  <span className="hidden text-[0.7rem] font-normal text-muted-foreground sm:block">{PILE_TEXT[way.pile]}</span>
                </th>
                {POOLS.map((p) => {
                  const r = slots[p.key].rows.find((x) => x.key === way.key)
                  return (
                    <TableCell key={p.key} className="text-right" style={r && { background: tint(r.cagr_pct - slots[p.key].index.cagr_pct) }}>
                      {r ? (
                        <>
                          <span className="block text-sm font-semibold sm:text-base">{pct(r.cagr_pct)}</span>
                          <span className="block text-[0.7rem] text-muted-foreground"><span className="hidden sm:inline">낙폭 </span>{pct(r.mdd_pct)}</span>
                        </>
                      ) : <span className="text-[0.7rem] text-muted-foreground">지수보다 낮음</span>}
                    </TableCell>
                  )
                })}
              </TableRow>
            ))}
            <TableRow className="border-t-2">
              <th scope="row" className="p-2 text-left font-normal text-muted-foreground sm:text-sm">지수를 사서 보유</th>
              {POOLS.map((p) => (
                <TableCell key={p.key} className="text-right">
                  <span className="block text-sm sm:text-base"><Signed value={slots[p.key].index.cagr_pct} className="text-foreground" /></span>
                  <span className="block text-[0.7rem] text-muted-foreground"><span className="hidden sm:inline">{p.index}, 낙폭 </span>{pct(slots[p.key].index.mdd_pct)}</span>
                </TableCell>
              ))}
            </TableRow>
            <TableRow>
              <th scope="row" className="p-2 text-left font-normal text-muted-foreground sm:text-sm">지수를 이긴 조합<span className="block text-[0.7rem]">슬롯 수와 교체 기준까지 바꿔서</span></th>
              {POOLS.map((p) => (
                <TableCell key={p.key} className="text-right sm:text-sm">{slots[p.key].grid.length}개 중 {beating(slots[p.key])}개</TableCell>
              ))}
            </TableRow>
          </TableBody>
        </Table>
      </div>
      <p className="text-xs text-muted-foreground">큰 숫자는 연복리, 작은 숫자는 최대 낙폭. 칸이 붉을수록 같은 시장의 지수보다 많이 높습니다.</p>
    </div>
  )
}
