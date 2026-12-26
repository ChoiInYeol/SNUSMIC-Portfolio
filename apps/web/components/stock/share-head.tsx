import { Badge } from "@workspace/ui/components/badge"
import Link from "next/link"

import { IndustryLink } from "@/components/market/industry-link"
import { Signed } from "@/components/signed"
import { WatchButton } from "@/components/watch/watch-button"
import { date } from "@/lib/format"

import { PriceNow } from "./price-now"
import type { SharePage } from "./share-page"

const VENUE: Record<string, string> = { KS: "코스피", KQ: "코스닥" }

/** What the share is, what it costs now, and whether a strategy holds it. */
export function ShareHead({ page }: { page: SharePage }) {
  const { share, stock, industry, strategies, reports, fund } = page, ranked = fund?.ranked
  const venue = share.market === "US" ? "미국" : VENUE[share.symbol?.split(".").at(-1) ?? ""] ?? "국내"
  const targeted = reports.filter((r) => r.target_hit != null)
  const facts = [
    stock && { label: "RS (99가 가장 강함)", value: stock.rs, detail: `한 달 전 ${stock.rs_month_ago ?? "–"}` },
    stock?.from_high != null && { label: "52주 최고가 대비", value: <Signed value={stock.from_high} />, detail: stock.return_12m != null && <>1년 수익률 <Signed value={stock.return_12m} /></> },
    ranked && { label: "RS (99가 가장 강함)", value: ranked.rs, detail: <Link href={`/market${share.market === "US" ? "?market=US" : ""}#funds`} className="tap-area underline-offset-4 hover:underline">업종 ETF {fund.of}개 중 {ranked.rank}위</Link> },
    ranked && { label: "1년 수익률", value: <Signed value={ranked.return_12m} />, detail: <>3개월 <Signed value={ranked.return_3m} /></> },
    reports.length > 0 && { label: "학회 리포트", value: `${reports.length}건`, detail: targeted.length > 0 && `목표가 도달 ${targeted.filter((r) => r.target_hit).length}건` },
  ].filter((f) => !!f)

  return (
    <header className="mb-6 flex flex-col gap-4">
      <div className="flex items-start justify-between gap-4">
        <div className="flex min-w-0 flex-col gap-1.5">
          <h1 className="text-2xl font-bold tracking-tight text-balance sm:text-3xl">{page.title}</h1>
          <p className="flex flex-wrap items-center gap-x-2.5 gap-y-1 text-xs text-muted-foreground">
            <span className="tabular-nums">{[page.title !== share.ticker && share.ticker, fund && [fund.holds, "ETF"].filter(Boolean).join(" "), venue].filter(Boolean).join(" · ")}</span>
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
      {strategies.length > 0 && (
        <ul className="flex flex-col gap-2 text-xs tabular-nums ended:hidden">
          {strategies.map((s) => (
            <li key={s.key} className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
              <Link href={s.href} className="tap-area shrink-0 rounded-md bg-accent px-2 py-1 font-semibold text-accent-foreground underline-offset-4 hover:underline">{s.state}</Link>
              <span>{s.text} {date(s.as_of)} 기준</span>
            </li>
          ))}
        </ul>
      )}
    </header>
  )
}
