"use client"

import { IconArrowRight, IconX } from "@tabler/icons-react"
import { Button } from "@workspace/ui/components/button"
import { Skeleton } from "@workspace/ui/components/skeleton"
import Link from "next/link"
import { useEffect, useState } from "react"

import { Sparkline } from "@/components/charts/sparkline"
import { StageMark, STAGE_TEXT } from "@/components/market/stage"
import { Signed } from "@/components/signed"
import { StockName } from "@/components/stock/stock-name"
import { num, pct } from "@/lib/format"
import { industryPath } from "@/lib/links"
import { decode, weeksOnSide, type RotationRow } from "@/lib/rotation"
import type { Market, Stock } from "@/lib/schemas"
import { loadStocks } from "@/lib/stock-rows"

const LEADERS = 5

/** The industry chosen on the map: its state today, the shares that carry it, and the way to its page. */
export function IndustryPanel({ market, row, overall, onClose }: { market: Market; row: RotationRow; overall: number | null; onClose: () => void }) {
  const weekly = decode(row.path), weeks = weeksOnSide(weekly, row.rs), change = row.rs - row.before
  const rs = [...weekly.slice(-52).flatMap((v) => v ?? []), row.rs]
  return (
    <div className="flex h-full flex-col gap-4">
      <div className="flex items-start justify-between gap-2">
        <div aria-live="polite" className="flex flex-col gap-1">
          <h3 className="text-base font-semibold tracking-tight text-balance break-keep">{row.name}</h3>
          <p className="flex flex-wrap items-center gap-x-2 text-xs text-muted-foreground"><StageMark stage={row.stage} className="font-medium text-foreground" />{STAGE_TEXT[row.stage]}</p>
        </div>
        <Button variant="ghost" size="icon-sm" onClick={onClose} aria-label="업종 선택 해제"><IconX /></Button>
      </div>
      <div className="flex items-end justify-between gap-4">
        <p className="flex flex-col gap-0.5">
          <span className="text-xs text-muted-foreground">현재 RS</span>
          <span className="flex items-baseline gap-1.5"><span className="text-3xl font-bold tracking-tight tabular-nums">{num(row.rs)}</span><span className="text-xs text-muted-foreground tabular-nums">한 달 {change > 0 ? "+" : change < 0 ? "-" : ""}{num(Math.abs(change))}</span></span>
        </p>
        <span className="flex min-w-0 flex-1 flex-col items-end gap-1 text-primary">
          <Sparkline values={rs} base={50} className="h-9 w-full max-w-32" />
        </span>
      </div>
      <p className="-mt-2 flex justify-between gap-2 text-xs text-muted-foreground"><span>{weeks == null ? "1년 넘게" : weeks ? `${weeks}주째` : "이번 주부터"} RS 50 {row.rs >= 50 ? "이상" : "미만"}</span><span>최근 1년</span></p>
      <dl className="grid grid-cols-3 gap-2 border-y py-3 text-xs">
        {[["1개월", <Signed key="1" value={row.return_1m} />], ["3개월", <Signed key="3" value={row.return_3m} />], ["50일선 위", pct(row.breadth, 0, false)]].map(([label, value]) => (
          <div key={String(label)} className="flex flex-col gap-0.5"><dt className="text-muted-foreground">{label}</dt><dd className="text-sm font-semibold tabular-nums">{value}</dd></div>
        ))}
      </dl>
      <Leaders key={`${market}:${row.name}`} market={market} industry={row.name} />
      {row.calls.targets > 0 && (
        <p className="text-xs text-muted-foreground tabular-nums">학회 리포트 목표가 도달 <span className="font-semibold text-foreground">{row.calls.hits}/{row.calls.targets}</span> ({pct((row.calls.hits / row.calls.targets) * 100, 0, false)}, 전체 {pct(overall, 0, false)})</p>
      )}
      <Button variant="outline" size="lg" className="mt-auto" render={<Link href={industryPath(market, row.name)} prefetch={false} />}>업종 상세<IconArrowRight data-icon="inline-end" /></Button>
    </div>
  )
}

/** Its strongest shares, from the list the screener below uses too: loaded when an industry is first chosen. */
function Leaders({ market, industry }: { market: Market; industry: string }) {
  const [found, setFound] = useState<Stock[] | null>(null)
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    let live = true
    loadStocks().then((all) => live && setFound(all.filter((s) => s.market === market && s.industry === industry).slice(0, LEADERS)), () => live && setFailed(true))
    return () => { live = false }
  }, [market, industry])
  if (failed) return null
  return (
    <div className="flex flex-col gap-2">
      <h4 className="text-xs text-muted-foreground">RS 상위 종목</h4>
      <ol className="flex flex-col gap-1.5 text-sm">
        {found ? found.map((s) => (
          <li key={s.ticker} className="flex items-baseline justify-between gap-2"><span className="min-w-0 truncate"><StockName name={s.name} ticker={s.ticker} /></span><span className="font-semibold tabular-nums">{s.rs}</span></li>
        )) : Array.from({ length: LEADERS }, (_, i) => <li key={i}><Skeleton className="h-5 w-full" /></li>)}
      </ol>
    </div>
  )
}
