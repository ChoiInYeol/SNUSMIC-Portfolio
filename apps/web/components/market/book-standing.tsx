import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"

import { RsTrack } from "@/components/market/rs-track"
import { StageMark } from "@/components/market/stage"
import { Signed } from "@/components/signed"
import { StockName } from "@/components/stock/stock-name"
import { reportedTickers } from "@/lib/data"
import { pct } from "@/lib/format"
import type { BookPosition } from "@/lib/schemas"

/** The model book's positions, heaviest first, with each one's strength and its industry's state. */
export function BookStanding({ positions }: { positions: BookPosition[] }) {
  return (
    <>
      <div className="hidden rounded-xl border md:block">
        <Table>
          <TableCaption className="sr-only">모델 포트폴리오 종목의 상대강도와 업종 상태</TableCaption>
          <TableHeader>
            <TableRow>
              <TableHead scope="col">종목</TableHead>
              <TableHead scope="col" className="text-right">비중</TableHead>
              <TableHead scope="col" className="text-right">수익률</TableHead>
              <TableHead scope="col" className="text-right">RS</TableHead>
              <TableHead scope="col" className="w-1/4"><span className="sr-only">한 달 전과 지금의 위치</span></TableHead>
              <TableHead scope="col" className="text-right">한 달 전</TableHead>
              <TableHead scope="col">업종</TableHead>
              <TableHead scope="col">업종 상태</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {positions.map((p) => (
              <TableRow key={`${p.market}-${p.ticker}`}>
                <th scope="row" className="p-2 text-left font-medium whitespace-nowrap">
                  <StockName name={p.name} ticker={p.ticker} linked={reportedTickers.has(p.ticker)} />
                </th>
                <TableCell className="text-right">{pct(p.weight_pct, 1, false)}</TableCell>
                <TableCell className="text-right"><Signed value={p.return_pct} /></TableCell>
                <TableCell className="text-right text-sm font-semibold">{p.rs ?? "–"}</TableCell>
                <TableCell><RsTrack now={p.rs} before={p.rs_month_ago} className="w-full" /></TableCell>
                <TableCell className="text-right text-muted-foreground">{p.rs_month_ago ?? "–"}</TableCell>
                <TableCell className="text-muted-foreground">{p.industry ?? "분류 없음"}</TableCell>
                <TableCell><StageMark stage={p.stage} /></TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      <ul className="flex flex-col divide-y rounded-xl border md:hidden" aria-label="모델 포트폴리오 종목의 상대강도">
        {positions.map((p) => (
          <li key={`${p.market}-${p.ticker}`} className="flex flex-col gap-1.5 p-3 text-sm">
            <div className="flex items-baseline justify-between gap-2">
              <span className="font-medium"><StockName name={p.name} ticker={p.ticker} linked={reportedTickers.has(p.ticker)} /> <span className="text-xs font-normal text-muted-foreground">비중 {pct(p.weight_pct, 1, false)}</span></span>
              <span className="font-semibold tabular-nums">{p.rs ?? "–"}</span>
            </div>
            <RsTrack now={p.rs} before={p.rs_month_ago} className="w-full" />
            <div className="flex flex-wrap gap-x-3 gap-y-1 text-xs text-muted-foreground">
              <span>수익률 <Signed value={p.return_pct} /></span><span>{p.industry ?? "업종 분류 없음"}</span>{p.stage && <StageMark stage={p.stage} />}
            </div>
          </li>
        ))}
      </ul>
    </>
  )
}
