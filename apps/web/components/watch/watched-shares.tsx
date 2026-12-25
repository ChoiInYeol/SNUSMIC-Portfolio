"use client"

import { IconRefresh } from "@tabler/icons-react"
import { Button } from "@workspace/ui/components/button"
import { Skeleton } from "@workspace/ui/components/skeleton"
import { Table, TableBody, TableCaption, TableCell, TableHead, TableHeader, TableRow } from "@workspace/ui/components/table"
import { useEffect, useState } from "react"

import { LiveDayChange, LivePrice, LiveStamp } from "@/components/live/live"
import { IndustryLink } from "@/components/market/industry-link"
import { Section } from "@/components/section"
import { StockName } from "@/components/stock/stock-name"
import type { Share, Stage } from "@/lib/schemas"

import { useShelf } from "./use-shelf"
import { WatchButton } from "./watch-button"

export function WatchedShares({ stages, className }: { stages: Record<string, Stage>; className?: string }) {
  const tickers = useShelf("watch"), some = tickers.length > 0
  const [known, setKnown] = useState<Map<string, Share> | "failed" | null>(null)
  const [tries, setTries] = useState(0)
  useEffect(() => {
    if (some) import("@/lib/download").then(({ download }) => download("universe")).then(({ shares }) => setKnown(new Map(shares.map((s) => [s.ticker, s]))), () => setKnown("failed"))
  }, [some, tries])
  if (!some) return null

  const rows = tickers.map((ticker) => ({ ticker, share: known instanceof Map ? known.get(ticker) : undefined }))
  const traded = (["KR", "US"] as const).flatMap((market) => rows.find((r) => r.share?.symbol && r.share.market === market)?.share ?? [])
  const name = ({ ticker, share }: (typeof rows)[number]) => share ? <StockName name={share.name} ticker={ticker} />
    : known === null ? <Skeleton className="h-4 w-28" />
    // A share can leave the list after it was starred. Without the list its code still opens the page.
    : known === "failed" ? <StockName name={ticker} ticker={ticker} /> : <span className="text-muted-foreground">{ticker} (지금은 이 사이트에 없는 종목)</span>
  const price = ({ ticker, share }: (typeof rows)[number]) => share?.symbol ? <LivePrice ticker={ticker} market={share.market} close={null} /> : share ? <span className="text-muted-foreground">거래 종료</span> : "–"
  const change = ({ ticker, share }: (typeof rows)[number]) => share?.symbol ? <LiveDayChange ticker={ticker} /> : "–"
  const industry = ({ share }: (typeof rows)[number]) => share?.industry ? <IndustryLink market={share.market} name={share.industry} stage={stages[`${share.market} ${share.industry}`]} /> : "–"
  const star = ({ ticker, share }: (typeof rows)[number]) => <WatchButton ticker={ticker} name={share?.name ?? ticker} />

  return (
    <Section id="watch" title="관심 종목" className={className} action={known === "failed" ? (
      <span role="alert" className="flex items-center gap-3 text-xs">
        종목 정보를 불러오지 못했습니다
        <Button variant="outline" onClick={() => { setKnown(null); setTries((n) => n + 1) }}><IconRefresh data-icon="inline-start" />다시 시도</Button>
      </span>
    ) : <span className="flex flex-wrap gap-x-4 gap-y-1">{traded.map((s) => <LiveStamp key={s.market} of={s.ticker} market={s.market} />)}</span>}>
      <div className="hidden rounded-xl border md:block">
        <Table>
          <TableCaption className="sr-only">관심 종목의 현재가, 등락률, RS, 업종</TableCaption>
          <TableHeader>
            <TableRow>
              <TableHead scope="col">종목</TableHead>
              <TableHead scope="col" className="text-right">현재가</TableHead>
              <TableHead scope="col" className="text-right">등락률</TableHead>
              <TableHead scope="col" className="text-right">RS</TableHead>
              <TableHead scope="col" className="ps-8">업종</TableHead>
              <TableHead scope="col"><span className="sr-only">관심 종목에서 빼기</span></TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map((r) => (
              <TableRow key={r.ticker}>
                <th scope="row" className="p-2 text-left font-medium">{name(r)}</th>
                <TableCell className="text-right">{price(r)}</TableCell>
                <TableCell className="text-right">{change(r)}</TableCell>
                <TableCell className="text-right font-semibold">{r.share?.rs ?? "–"}</TableCell>
                <TableCell className="ps-8">{industry(r)}</TableCell>
                <TableCell className="text-right">{star(r)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      <ul className="flex flex-col divide-y rounded-xl border md:hidden">
        {rows.map((r) => (
          <li key={r.ticker} className="flex items-center gap-2 py-2.5 ps-3 pe-1.5 text-sm">
            <div className="flex min-w-0 flex-1 flex-col gap-0.5">
              <span className="truncate font-medium">{name(r)}</span>
              <span className="flex flex-wrap gap-x-3 text-xs text-muted-foreground tabular-nums">{r.share?.rs != null && <span>RS {r.share.rs}</span>}{r.share?.industry && industry(r)}</span>
            </div>
            <div className="flex flex-col items-end gap-0.5 tabular-nums"><span className="font-medium">{price(r)}</span>{r.share?.symbol && <span className="text-xs">{change(r)}</span>}</div>
            {star(r)}
          </li>
        ))}
      </ul>
    </Section>
  )
}
