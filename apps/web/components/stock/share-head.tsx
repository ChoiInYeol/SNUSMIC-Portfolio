import { Badge } from "@workspace/ui/components/badge"
import Link from "next/link"

import { LiveReturn, LiveToStop } from "@/components/live/live"
import { IndustryLink } from "@/components/market/industry-link"
import { Signed } from "@/components/signed"
import { WatchButton } from "@/components/watch/watch-button"
import { pct, price } from "@/lib/format"

import { PriceNow } from "./price-now"
import type { SharePage } from "./share-page"
import { costOf } from "./trade"

const ROW = "flex items-baseline gap-x-3 tabular-nums"
const CHIP = "tap-area shrink-0 rounded-md bg-accent px-2 py-1 font-semibold text-accent-foreground underline-offset-4 hover:underline"
const VENUE: Record<string, string> = { KS: "코스피", KQ: "코스닥" }

/** What the share is, what it costs now, and what the model does with it. */
export function ShareHead({ page }: { page: SharePage }) {
  const { share, stock, industry, held, lists, reports } = page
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
          <h1 className="text-2xl font-bold tracking-tight text-balance break-keep sm:text-3xl">{page.title}</h1>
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
      {(held || lists.length > 0) && (
        <ul className="flex flex-col gap-2 text-xs">
          {held && (
            <li className={ROW}>
              <Link href="/portfolio" className={CHIP}>모델 보유</Link>
              <span className="flex flex-wrap gap-x-4 gap-y-1">
                <span>비중 {pct(held.weight_pct, 1, false)}</span>
                <span>수익률 <LiveReturn ticker={share.ticker} entry={costOf(held)} fallback={held.return_pct} className="font-semibold" /></span>
                {held.exit_pending ? <span className="font-semibold">다음 거래일 매도</span>
                  : held.stop != null && <span>손절가 {price(held.stop, share.market)} (<LiveToStop ticker={share.ticker} stop={held.stop} close={held.price} />)</span>}
              </span>
            </li>
          )}
          {lists.map((list) => (
            <li key={list.kind} className={ROW}>
              <Link href="/ideas" className={CHIP}>{list.kind}</Link>
              <span>{list.titles.join(", ")}</span>
            </li>
          ))}
        </ul>
      )}
    </header>
  )
}
