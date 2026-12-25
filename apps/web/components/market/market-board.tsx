"use client"

import { SegmentedControl, SegmentedControlItem } from "@workspace/ui/components/segmented-control"
import { useMemo } from "react"

import { IndustryChanges } from "@/components/market/industry-changes"
import { IndustryList } from "@/components/market/industry-list"
import { IndustryPanel } from "@/components/market/industry-panel"
import { MarketSwitch } from "@/components/market/market-switch"
import { RotationMap } from "@/components/market/rotation-map"
import { SectorFunds } from "@/components/market/sector-funds"
import { StockScreener } from "@/components/market/stock-screener"
import { Section } from "@/components/section"
import { num } from "@/lib/format"
import { setQuery, useQueryState, useQueryText } from "@/lib/query"
import { changesOf, FEW, type Rotation } from "@/lib/rotation"
import type { Market, SectorFunds as Ranking, Stock } from "@/lib/schemas"
import { readScreen, toMarket, type Marks } from "@/lib/screen"

type MarketBoardProps = {
  years: Record<Market, Rotation>
  heldIndustries: Record<Market, string[]>
  funds: Record<Market, Ranking>
  overall: number | null // % of all the clubs' targets that were reached
  initial: Record<Market, Stock[]>
  totals: Record<Market, number>
  marks: Marks
}

/** One market and one industry are chosen for the whole page, in its address. */
export function MarketBoard({ years, heldIndustries, funds, overall, initial, totals, marks }: MarketBoardProps) {
  const query = useQueryText(), screen = useMemo(() => readScreen(query), [query]), { market } = screen
  const [look, setLook] = useQueryState("look", "map")
  const [picked, setPicked] = useQueryState("at", "")
  const [since, setSince] = useQueryState("since", "1")
  const year = years[market], row = year.rows.find((r) => r.name === picked) ?? null, weeks = since === "4" ? 4 : 1
  const owned = useMemo(() => new Set(heldIndustries[market]), [heldIndustries, market])
  const changes = useMemo(() => changesOf(year, weeks), [year, weeks])
  const moves = useMemo(() => [changes.entered, changes.turning, changes.left].flatMap((group) => group.slice(0, FEW)), [changes])
  const names = useMemo(() => year.rows.map((r) => r.name), [year])
  return (
    <>
      <MarketSwitch years={years} market={market} onMarket={(next) => setQuery(toMarket(next))} />
      <Section
        id="industries" title="강한 업종과 약한 업종" description="업종의 RS와 수익률은 그 업종 종목들의 가운데 값입니다." className="mt-8"
        action={
          <SegmentedControl aria-label="업종을 보는 방법" value={look} onValueChange={(v) => v && setLook(String(v))}>
            <SegmentedControlItem value="map">지도</SegmentedControlItem>
            <SegmentedControlItem value="list">목록</SegmentedControlItem>
          </SegmentedControl>
        }
      >
        {look === "list" ? <IndustryList key={market} year={year} /> : <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_19rem]">
          <RotationMap key={market} year={year} moves={moves} since={changes.since} held={owned} selected={row?.name ?? null} onSelect={setPicked} />
          {/* Beside the map the card is as tall as what it says, and never taller than the map. */}
          <div className="relative">
            <aside aria-label={row ? "선택한 업종" : "흐름이 바뀐 업종"} className="rounded-xl border bg-card p-4 lg:absolute lg:inset-x-0 lg:top-0 lg:max-h-full lg:overflow-y-auto">
              {row
                ? <IndustryPanel market={market} row={row} overall={overall} onClose={() => setPicked(null)} />
                : <IndustryChanges changes={changes} since={year.dates[changes.since]!} weeks={weeks} onWeeks={setSince} onSelect={setPicked} />}
            </aside>
          </div>
        </div>}
      </Section>
      <SectorFunds key={market} market={market} ranking={funds[market]} />
      <Section
        id="screener" title="종목 찾기"
        description={market === "KR"
          ? `시가총액이 큰 국내 ${num(totals.KR)}종목에서 찾습니다. PER, ROE, 배당은 값이 아니라 그중 상위 몇 %인지로 보여 줍니다.`
          : `시가총액이 큰 미국 ${num(totals.US)}종목에서 찾습니다. 배당은 값이 아니라 그중 상위 몇 %인지로 보여 줍니다. PER과 ROE는 국내 종목에만 있습니다.`}
      >
        <StockScreener screen={screen} industries={names} initial={initial[market]} total={totals[market]} marks={marks} />
      </Section>
    </>
  )
}
