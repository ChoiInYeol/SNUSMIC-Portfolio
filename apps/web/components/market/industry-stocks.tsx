"use client"

import { SegmentedControl, SegmentedControlItem } from "@workspace/ui/components/segmented-control"
import { useMemo, useRef, useState } from "react"

import { Sparkline } from "@/components/charts/sparkline"
import { LiveStamp } from "@/components/live/live"
import { ShowAll } from "@/components/market/show-all"
import { SortPick } from "@/components/market/sort-pick"
import { StockTable } from "@/components/market/stock-table"
import { Section } from "@/components/section"
import { setQuery, useQueryText } from "@/lib/query"
import { decode } from "@/lib/rotation"
import type { Market } from "@/lib/schemas"
import { columnsOf, compareStocks, known, measure, MEASURE_KEYS, parseSort, sortText, VIEW_NAME, type Listed, type Marks, type MeasureKey, type View } from "@/lib/screen"

const FIRST = 20

/** Every share of an industry, strongest first. `lines` is a year of weekly RS by ticker, two digits a week. */
export function IndustryStocks({ market, name, stocks, lines, marks }: { market: Market; name: string; stocks: Listed[]; lines: Record<string, string>; marks: Marks }) {
  const query = useQueryText()
  const { sort, view } = useMemo(() => {
    const q = new URLSearchParams(query)
    return { sort: parseSort(q.get("sort"), market), view: (q.get("cols") === "value" ? "value" : "trend") as View }
  }, [query, market])
  const [all, setAll] = useState(false)
  const list = useRef<HTMLDivElement>(null)
  const rows = useMemo(() => [...stocks].sort((a, b) => compareStocks(a, b, sort)), [stocks, sort])
  const ranked = stocks.filter((s) => s.rs != null).length, columns = ranked ? columnsOf({ market, view, ranges: {}, sort }) : []
  const sortBy = (key: MeasureKey) => {
    const next = sortText({ key, desc: sort.key === key ? !sort.desc : !measure(key).low })
    setQuery({ sort: next === "rs" ? null : next })
  }
  const shape = { title: "최근 1년 RS", draw: (s: Listed) => <span className="text-primary"><Sparkline values={[...decode(lines[s.ticker] ?? "").flatMap((v) => v ?? []), ...(s.rs == null ? [] : [s.rs])]} base={50} className="w-20" /></span> }
  return (
    <Section
      id="stocks" title={`종목 ${stocks.length}개`}
      description={ranked < stocks.length ? "RS와 수익률은 시가총액이 큰 종목만 계산합니다." : undefined}
      action={ranked > 0 && (
        <div className="flex items-center gap-2">
          <SortPick value={sort.key} items={MEASURE_KEYS.filter((key) => known(key, market)).map((key) => ({ value: key, label: measure(key).order }))} onSort={sortBy} />
          <SegmentedControl aria-label="표에서 볼 항목" value={view} onValueChange={(v) => v && setQuery({ cols: v === "value" ? "value" : null })}>
            <SegmentedControlItem value="trend">{VIEW_NAME.trend}</SegmentedControlItem>
            <SegmentedControlItem value="value">{VIEW_NAME.value[market]}</SegmentedControlItem>
          </SegmentedControl>
        </div>
      )}
    >
      <div ref={list} className="flex flex-col gap-3">
        <StockTable stocks={all ? rows : rows.slice(0, FIRST)} columns={columns} marks={marks} sort={sort} onSort={sortBy} label={`${name} 업종 종목 ${stocks.length}개`} industry={false} shape={ranked && view === "trend" ? shape : undefined} />
        <div className="flex flex-wrap items-center justify-between gap-2">
          <LiveStamp of={rows[0]!.ticker} market={market} />
          {rows.length > FIRST && <ShowAll list={list} first={FIRST} label={`종목 ${rows.length}개 모두 보기`} all={all} onAll={setAll} />}
        </div>
      </div>
    </Section>
  )
}
