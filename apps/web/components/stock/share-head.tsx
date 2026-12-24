import { Badge } from "@workspace/ui/components/badge"
import Link from "next/link"

import { IndustryLink } from "@/components/market/industry-link"
import { Signed } from "@/components/signed"
import { WatchButton } from "@/components/watch/watch-button"
import { date, pct } from "@/lib/format"
import { STRATEGY } from "@/lib/sizing"

import { PriceNow } from "./price-now"
import type { SharePage } from "./share-page"

const VENUE: Record<string, string> = { KS: "코스피", KQ: "코스닥" }

/** What the share is, what it costs now, and whether the strategy holds it. */
export function ShareHead({ page }: { page: SharePage }) {
  const { share, stock, industry, strategy, reports } = page
  const venue = share.market === "US" ? "미국" : VENUE[share.symbol?.split(".").at(-1) ?? ""] ?? "국내"
  const targeted = reports.filter((r) => r.target_hit != null)
  const facts = [
    stock && { label: "RS", value: stock.rs, detail: `한 달 전 ${stock.rs_month_ago ?? "–"}` },
    stock?.from_high != null && { label: "52주 고점 대비", value: <Signed value={stock.from_high} />, detail: stock.return_12m != null && <>1년 <Signed value={stock.return_12m} /></> },
    reports.length > 0 && { label: "학회 리포트", value: `${reports.length}건`, detail: targeted.length > 0 && `도달 ${targeted.filter((r) => r.target_hit).length}/${targeted.length}` },
  ].filter((f) => !!f)

  return (
    <header className="mb-6 flex flex-col gap-4">
      <div className="flex items-start justify-between gap-4">
        <div className="flex min-w-0 flex-col gap-1.5">
          <h1 className="text-2xl font-bold tracking-tight text-balance sm:text-3xl">{page.title}</h1>
          <p className="flex flex-wrap items-center gap-x-2.5 gap-y-1 text-xs text-muted-foreground">
            <span className="tabular-nums">{[page.fund ? (page.named ? `${share.name} ETF` : "ETF") : page.named && share.ticker, venue].filter(Boolean).join(" · ")}</span>
            {!share.symbol && <Badge variant="secondary">거래 종료</Badge>}
            {industry ? <IndustryLink market={share.market} name={industry.name} stage={industry.stage} className="text-foreground" /> : share.industry && <span>{share.industry}</span>}
          </p>
        </div>
        <WatchButton ticker={share.ticker} name={share.name} label />
      </div>
      <div className="flex flex-wrap items-end justify-between gap-x-12 gap-y-4">
        {share.symbol && <PriceNow ticker={share.ticker} market={share.market} close={page.close} />}
        {facts.length > 0 && (
          <dl className="grid auto-cols-fr grid-flow-col gap-x-3 max-sm:w-full sm:gap-x-9">
            {facts.map((f) => (
              <div key={f.label} className="flex min-w-0 flex-col gap-0.5">
                <dt className="text-xs text-muted-foreground">{f.label}</dt>
                <dd className="text-lg leading-tight font-semibold tabular-nums">{f.value}</dd>
                {f.detail && <dd className="text-xs text-muted-foreground tabular-nums">{f.detail}</dd>}
              </div>
            ))}
          </dl>
        )}
      </div>
      {strategy && (
        <p className="flex flex-wrap items-baseline gap-x-3 gap-y-1 text-xs tabular-nums ended:hidden">
          <Link href="/strategy" className="tap-area shrink-0 rounded-md bg-accent px-2 py-1 font-semibold text-accent-foreground underline-offset-4 hover:underline">{strategy.state}</Link>
          <span>{STRATEGY.name}, 비중 {pct(strategy.weight_pct, strategy.weight_pct % 1 ? 1 : 0, false)}, {date(strategy.as_of)} 기준</span>
        </p>
      )}
    </header>
  )
}
