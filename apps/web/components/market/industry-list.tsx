"use client"

import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import { cn } from "@workspace/ui/lib/utils"

import { RsSpread } from "@/components/market/rs-track"
import { StageMark } from "@/components/market/stage"
import { Signed } from "@/components/signed"
import { num } from "@/lib/format"
import type { Industry } from "@/lib/schemas"

/** The same industries as rows: the map's table view, plus how widely each one's shares are spread. */
export function IndustryList({ industries, selected, onSelect }: { industries: Industry[]; selected: string; onSelect: (name: string) => void }) {
  const name = (i: Industry) => (
    <button type="button" aria-pressed={i.name === selected} onClick={() => onSelect(i.name)}
      className="rounded-sm text-left font-medium underline-offset-4 outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring">
      {i.name}
    </button>
  )
  return (
    <div className="flex min-w-0 flex-col gap-2">
      <div className="hidden max-h-[29.5rem] overflow-y-auto rounded-xl border bg-card md:block">
        <Table>
          <TableCaption className="sr-only">업종별 상대강도, 강한 순</TableCaption>
          <TableHeader>
            <TableRow>
              <TableHead scope="col">업종</TableHead>
              <TableHead scope="col">상태</TableHead>
              <TableHead scope="col" className="w-2/5">종목들의 RS (0~100)</TableHead>
              <TableHead scope="col" className="text-right">RS</TableHead>
              <TableHead scope="col" className="text-right">한 달 전</TableHead>
              <TableHead scope="col" className="text-right">1개월</TableHead>
              <TableHead scope="col" className="text-right">3개월</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {industries.map((i) => (
              <TableRow key={i.name} className={cn(i.name === selected && "bg-accent/50")}>
                <th scope="row" className="max-w-48 p-2 text-left">{name(i)} <span className="text-[0.7rem] font-normal text-muted-foreground">{i.stocks}</span></th>
                <TableCell><StageMark stage={i.stage} /></TableCell>
                <TableCell><RsSpread values={i.spread} median={i.rs} /></TableCell>
                <TableCell className="text-right font-semibold">{num(i.rs)}</TableCell>
                <TableCell className="text-right text-muted-foreground">{num(i.rs_month_ago)}</TableCell>
                <TableCell className="text-right"><Signed value={i.return_1m} /></TableCell>
                <TableCell className="text-right"><Signed value={i.return_3m} /></TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      <ul className="flex max-h-[32rem] flex-col divide-y overflow-y-auto rounded-xl border bg-card md:hidden" aria-label="업종별 상대강도, 강한 순">
        {industries.map((i) => (
          <li key={i.name} className={cn("flex flex-col gap-2 p-3 text-sm", i.name === selected && "bg-accent/50")}>
            <div className="flex items-baseline justify-between gap-2">{name(i)}<span className="font-semibold tabular-nums">{num(i.rs)}</span></div>
            <RsSpread values={i.spread} median={i.rs} />
            <div className="flex flex-wrap gap-x-3 text-xs text-muted-foreground">
              <StageMark stage={i.stage} /><span className="tabular-nums">한 달 전 {num(i.rs_month_ago)}</span><span>1개월 <Signed value={i.return_1m} /></span><span>{i.stocks}종목</span>
            </div>
          </li>
        ))}
      </ul>
      <p className="text-xs text-muted-foreground">가는 선 하나가 종목 하나, 굵은 선은 업종의 중앙값입니다. 오른쪽에 몰려 있을수록 업종 전체가 강합니다.</p>
    </div>
  )
}
