"use client"

import { IconChevronLeft, IconChevronRight, IconX } from "@tabler/icons-react"
import { Button } from "@workspace/ui/components/button"
import { Skeleton } from "@workspace/ui/components/skeleton"
import Link from "next/link"
import { useMemo } from "react"

import { IndustryLink } from "@/components/market/industry-link"
import { Sources } from "@/components/report-cells"
import { CallChart } from "@/components/reports/call-chart"
import { Swatch } from "@/components/reports/swatch"
import { Signed } from "@/components/signed"
import { StockName } from "@/components/stock/stock-name"
import { callPath } from "@/lib/call-path"
import { date, pct } from "@/lib/format"
import { retryPastPrices, usePastPrices } from "@/lib/prices/use-history"
import { resultOf, type WallReport } from "@/lib/wall"

/**
 * One report, opened from its square: what it called for, what became of it, and the price since. It stays in view while
 * the squares scroll behind it, on a phone above the menu bar.
 */
export function WallCard({ report: r, club, industry, own, onTurn, onClose }: {
  report: WallReport
  club: string
  industry: string | null
  /** The page is already this club's. */
  own: boolean
  onTurn: (way: 1 | -1) => void
  onClose: () => void
}) {
  const { state, history } = usePastPrices(r.ticker)
  const path = useMemo(() => history && callPath(history, r), [history, r])

  return (
    <section
      aria-label={`${r.name} 리포트`} onKeyDown={(e) => { if (e.key === "Escape") onClose() }}
      className="sticky bottom-[calc(3.25rem+1px+env(safe-area-inset-bottom))] z-10 -mx-3.5 -mb-5 grid gap-x-8 gap-y-3 border-t bg-popover/95 px-3.5 pt-3 pb-4 shadow-[0_-12px_32px_oklch(0_0_0/0.45)] backdrop-blur sm:bottom-3 sm:mx-0 sm:mb-0 sm:rounded-xl sm:border sm:p-4 md:grid-cols-[17rem_minmax(0,1fr)] motion-safe:animate-in motion-safe:duration-200 motion-safe:fade-in-0 motion-safe:slide-in-from-bottom-4"
    >
      <div className="flex min-w-0 flex-col gap-2.5">
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <h3 className="flex items-center gap-2 text-base leading-tight font-semibold">
              <Swatch look={resultOf(r, "now")} lit className="size-3 rounded-[4px]" />
              <span className="truncate"><StockName name={r.name} ticker={r.ticker} /></span>
            </h3>
            <p className="mt-1 flex flex-wrap gap-x-2.5 text-xs text-muted-foreground tabular-nums">
              {own ? <span>{club}</span> : <Link href={`/clubs/${r.club}`} prefetch={false} className="tap-area underline-offset-4 hover:underline">{club}</Link>}
              <span>{date(r.date)} 발간</span>
              <IndustryLink market={r.market === "US" ? "US" : "KR"} name={industry} />
            </p>
          </div>
          <div className="-mt-1 -me-1 flex shrink-0">
            <Button variant="ghost" size="icon" className="size-9 md:size-7" aria-label="이전 리포트" onClick={() => onTurn(-1)}><IconChevronLeft aria-hidden /></Button>
            <Button variant="ghost" size="icon" className="size-9 md:size-7" aria-label="다음 리포트" onClick={() => onTurn(1)}><IconChevronRight aria-hidden /></Button>
            <Button variant="ghost" size="icon" className="size-9 md:size-7" aria-label="닫기" onClick={onClose}><IconX aria-hidden /></Button>
          </div>
        </div>
        <dl className="grid grid-cols-3 gap-2" aria-live="polite">
          <Fact label="현재 수익률"><Signed value={r.return_pct} digits={digits(r.return_pct)} /></Fact>
          <Fact label="2년 안 최고"><Signed value={r.peak_pct} digits={digits(r.peak_pct)} /></Fact>
          <Fact label="목표 수익률">{pct(r.upside_pct, 0)}</Fact>
        </dl>
        <p className="flex flex-wrap justify-between gap-x-3 gap-y-1 text-xs text-muted-foreground">
          <span>{r.target_hit == null ? (r.upside_pct == null ? "목표가 없음" : "주가 자료가 없어 계산하지 못함") : !r.target_hit ? "목표가 미도달" : `발간 ${r.days_to_target}일 만에 목표가 도달`}</span>
          <Sources r={r} />
        </p>
      </div>
      {state === "loading" ? <Skeleton className="h-41 w-full rounded-md sm:h-45" />
        : path ? <CallChart path={path} upside={r.upside_pct} name={r.name} />
        : (
          <div className="flex h-24 flex-col items-center justify-center gap-2 rounded-md border border-dashed text-xs text-muted-foreground md:h-auto">
            {state === "failed"
              ? <>주가를 불러오지 못했습니다.<Button variant="outline" size="sm" onClick={() => retryPastPrices(r.ticker)}>다시 시도</Button></>
              : state === "none" ? <span className="text-center">지금은 거래되지 않는 종목입니다.<br />수익률은 마지막 거래일 종가로 계산했습니다.</span>
                : "발간일 주가가 없습니다."}
          </div>
        )}
    </section>
  )
}

const digits = (value: number | null) => (Math.abs(value ?? 0) >= 100 ? 0 : 1)

function Fact({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col">
      <dt className="text-[0.6875rem] text-muted-foreground">{label}</dt>
      <dd className="text-lg leading-tight font-semibold tracking-tight tabular-nums">{children}</dd>
    </div>
  )
}
