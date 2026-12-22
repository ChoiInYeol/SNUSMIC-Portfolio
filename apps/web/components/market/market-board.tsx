"use client"

import { SegmentedControl, SegmentedControlItem } from "@workspace/ui/components/segmented-control"
import { useMemo, useRef, useState } from "react"

import { IndustryList } from "@/components/market/industry-list"
import { IndustryMap } from "@/components/market/industry-map"
import { IndustryPanel } from "@/components/market/industry-panel"
import { StockRanking } from "@/components/market/stock-ranking"
import { Section } from "@/components/section"
import { date } from "@/lib/format"
import type { BookPosition, Industry, Market, Stock } from "@/lib/schemas"

const NAME: Record<Market, string> = { KR: "국내", US: "미국" }

/** Map, selected industry and share ranking share one market and one selection. */
export function MarketBoard({ industries, asOf, positions, initial, totals, reported }: {
  industries: Industry[]
  asOf: Record<Market, string>
  positions: BookPosition[]
  initial: Record<Market, Stock[]>
  totals: Record<Market, number>
  reported: string[]
}) {
  const [market, setMarket] = useState<Market>("KR")
  const [look, setLook] = useState<"map" | "list">("map")
  const [picked, setPicked] = useState<Partial<Record<Market, string>>>({})
  const [filter, setFilter] = useState<string | null>(null)
  const ranking = useRef<HTMLDivElement>(null)

  const own = useMemo(() => industries.filter((i) => i.market === market), [industries, market])
  const book = useMemo(() => positions.filter((p) => p.market === market), [positions, market])
  const heldIndustries = useMemo(() => new Set(book.flatMap((p) => p.industry ?? [])), [book])
  const held = useMemo(() => new Set(book.map((p) => p.ticker)), [book])
  const linked = useMemo(() => new Set(reported), [reported])
  const names = useMemo(() => own.map((i) => i.name).sort((a, b) => a.localeCompare(b, "ko")), [own])
  const industry = own.find((i) => i.name === picked[market]) ?? own[0]!
  const select = (name: string) => setPicked((p) => ({ ...p, [market]: name }))
  const leading = own.filter((i) => i.stage === "주도")

  return (
    <>
      <Section
        id="industries"
        title={`${NAME[market]} 업종 지도`}
        description={`업종 ${own.length}개 중 ${leading.length}개가 강하면서 더 강해지고 있습니다${leading.length ? `. 그중 가장 강한 곳은 ${leading.slice(0, 3).map((i) => i.name).join(", ")}입니다` : ""}. ${date(asOf[market])} 종가 기준.`}
        action={
          <div className="flex flex-wrap gap-2">
            <SegmentedControl aria-label="시장" value={market} onValueChange={(v) => {
              if (!v) return
              setMarket(v as Market)
              setFilter(null)
            }}>
              <SegmentedControlItem value="KR">국내</SegmentedControlItem>
              <SegmentedControlItem value="US">미국</SegmentedControlItem>
            </SegmentedControl>
            <SegmentedControl aria-label="보기" value={look} onValueChange={(v) => v && setLook(v as "map" | "list")}>
              <SegmentedControlItem value="map">지도</SegmentedControlItem>
              <SegmentedControlItem value="list">목록</SegmentedControlItem>
            </SegmentedControl>
          </div>
        }
      >
        <div className="grid items-start gap-4 lg:grid-cols-[minmax(0,1fr)_19rem]">
          {look === "map"
            ? <IndustryMap industries={own} held={heldIndustries} selected={industry.name} onSelect={select} />
            : <IndustryList industries={own} selected={industry.name} onSelect={select} />}
          <IndustryPanel industry={industry} held={held} onRanking={() => {
            setFilter(industry.name)
            const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches
            ranking.current?.scrollIntoView({ behavior: calm ? "auto" : "smooth" })
          }} />
        </div>
      </Section>

      <div ref={ranking} className="mt-12 scroll-mt-16">
        <Section
          id="ranking"
          title={`${NAME[market]} 종목 순위`}
          description="RS(상대강도)는 같은 시장의 다른 종목보다 얼마나 올랐는지를 1~99로 매긴 순위입니다. 기간별 RS는 12개월, 6개월, 3개월, 1개월 수익률을 저마다 견준 순위로, 왼쪽이 오래된 흐름이고 점선은 70입니다. 가중 RS는 3개월, 6개월, 12개월 RS를 5:3:2로 더해 최근을 더 반영합니다. RS는 3, 6, 9, 12개월 수익률을 4:2:2:2로 더한 값이라 실제로는 12개월에 가깝고, 실험의 규칙은 이 값을 씁니다."
        >
          <StockRanking market={market} industries={names} industry={filter} onIndustry={setFilter} initial={initial[market]} total={totals[market]} held={held} linked={linked} />
        </Section>
      </div>
    </>
  )
}
