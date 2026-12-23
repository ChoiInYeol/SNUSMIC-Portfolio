"use client"

import { SegmentedControl, SegmentedControlItem } from "@workspace/ui/components/segmented-control"
import { useMemo } from "react"

import { IndustryChanges } from "@/components/market/industry-changes"
import { IndustryList } from "@/components/market/industry-list"
import { IndustryPanel } from "@/components/market/industry-panel"
import { MarketSwitch } from "@/components/market/market-switch"
import { RotationMap } from "@/components/market/rotation-map"
import { StockScreener } from "@/components/market/stock-screener"
import { Section } from "@/components/section"
import { setQuery, useQueryState, useQueryText } from "@/lib/query"
import { changesOf, FEW, type Rotation } from "@/lib/rotation"
import type { Market, Stock } from "@/lib/schemas"
import { readScreen, toMarket, type Marks } from "@/lib/screen"

type MarketBoardProps = {
  years: Record<Market, Rotation>
  heldIndustries: Record<Market, string[]>
  overall: number | null // % of all the clubs' targets that were reached
  initial: Record<Market, Stock[]>
  totals: Record<Market, number>
  marks: Marks
}

/** One market and one industry are chosen for the whole page, in its address. */
export function MarketBoard({ years, heldIndustries, overall, initial, totals, marks }: MarketBoardProps) {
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
        id="industries" title="업종" className="mt-8"
        action={
          <SegmentedControl aria-label="보기" value={look} onValueChange={(v) => v && setLook(String(v))}>
            <SegmentedControlItem value="map">지도</SegmentedControlItem>
            <SegmentedControlItem value="list">목록</SegmentedControlItem>
          </SegmentedControl>
        }
      >
        {look === "list" ? <IndustryList key={market} year={year} /> : <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_19rem]">
          <RotationMap key={market} year={year} moves={moves} since={changes.since} held={owned} selected={row?.name ?? null} onSelect={setPicked} />
          {/* Beside the map the card is as tall as what it says, and never taller than the map. */}
          <div className="relative">
            <aside aria-label={row ? "선택한 업종" : "달라진 업종"} className="rounded-xl border bg-card p-4 lg:absolute lg:inset-x-0 lg:top-0 lg:max-h-full lg:overflow-y-auto">
              {row
                ? <IndustryPanel market={market} row={row} overall={overall} onClose={() => setPicked(null)} />
                : <IndustryChanges changes={changes} since={year.dates[changes.since]!} weeks={weeks} onWeeks={setSince} onSelect={setPicked} />}
            </aside>
          </div>
        </div>}
      </Section>
      <Section id="screener" title="종목 찾기" description={market === "KR" ? "저PER, ROE처럼 상위로 표시한 값은 국내 종목 안의 순위입니다." : "배당수익률은 미국 종목 안의 순위이며, PER와 ROE는 국내 종목만 제공합니다."}>
        <StockScreener screen={screen} industries={names} initial={initial[market]} total={totals[market]} marks={marks} />
      </Section>
    </>
  )
}
