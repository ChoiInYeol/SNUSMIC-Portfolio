import type { Metadata } from "next"
import { notFound } from "next/navigation"
import { Suspense } from "react"
import { Skeleton } from "@workspace/ui/components/skeleton"

import { PageHeader } from "@/components/page-header"
import { StockName } from "@/components/stock/stock-name"
import { industryOf, sectorOf, universeData } from "@/lib/data"
import { num } from "@/lib/format"

type Props = PageProps<"/market/[market]/[industry]">

async function load(params: Props["params"]) {
  const { market: code, industry } = await params
  const market = code === "kr" ? "KR" : code === "us" ? "US" : null, name = decodeURIComponent(industry)
  const shares = market ? universeData.shares.filter((s) => s.market === market && s.industry === name) : []
  return market && shares.length ? { market, name, shares, now: industryOf(market, name), line: sectorOf(market, name) } : null
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const found = await load(params)
  return { title: found ? `${found.name} 업종` : "업종" }
}

export default function IndustryPage({ params }: Props) {
  return <Suspense fallback={<Skeleton className="h-96 w-full" />}><Industry params={params} /></Suspense>
}

async function Industry({ params }: Pick<Props, "params">) {
  const found = await load(params)
  if (!found) notFound()
  return (
    <>
      <PageHeader title={found.name} meta={`${found.market === "US" ? "미국" : "국내"} ${num(found.shares.length)}종목`} />
      <ul className="flex flex-col gap-2 text-sm">{found.shares.map((s) => <li key={s.ticker}><StockName name={s.name} ticker={s.ticker} /></li>)}</ul>
    </>
  )
}
