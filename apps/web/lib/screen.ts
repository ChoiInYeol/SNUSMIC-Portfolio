import { readOrder, writeOrder } from "./order.ts"
import type { Market, Stock } from "./schemas.ts"

/**
 * The stock screener: what can be asked of a share, how it is spelled in the address, and the ready-made sets. A measure
 * is counted the way it is shown, so a chip, a column and the address hold the same number: a percentile (99 is best)
 * becomes "상위 1%".
 */
/** A share in a list. One too small to be ranked has nothing but its name; the screener holds ranked ones only. */
export type Listed = Omit<Stock, "rs"> & { rs: number | null }

type Measure = {
  label: string
  head: readonly [string, string?] // over a column, the second line small
  order: string // as an order to choose, best first
  unit: "" | "%" | "위" | "상위"
  of: (s: Listed) => number | null
  steps: string[] // the ranges offered, spelled as in the address
  low?: true // the smaller, the better
  korea?: true // known for Korean shares only
}

const top = (percentile: number | null) => (percentile == null ? null : 100 - percentile)
const share = (label: string, order: string, key: "earnings" | "book" | "roe" | "growth" | "foreign" | "dividend", more?: { korea: true }): Measure =>
  ({ label, head: [label, "상위"], order, unit: "상위", of: (s) => top(s[key]), steps: ["..10", "..20", "..30", "..50"], low: true, ...more })

const MEASURES = {
  rs: { label: "RS", head: ["RS"], order: "RS 높은 순", unit: "", of: (s) => s.rs, steps: ["90..", "80..", "70..", "50..", "..50", "..20"] },
  rise: { label: "RS 한 달 변화", head: ["RS 변화", "한 달"], order: "RS 많이 오른 순", unit: "", of: (s) => (s.rs == null || s.rs_month_ago == null ? null : s.rs - s.rs_month_ago), steps: ["30..", "20..", "10..", "..-10", "..-20"] },
  high: { label: "52주 최고가 대비", head: ["최고가 대비", "52주"], order: "52주 최고가에 가까운 순", unit: "%", of: (s) => s.from_high, steps: ["-5..", "-10..", "-25..", "..-30", "..-50"] },
  r1: { label: "1개월 수익률", head: ["1개월", "수익률"], order: "1개월 수익률 높은 순", unit: "%", of: (s) => s.return_1m, steps: ["20..", "10..", "0..", "..0", "..-10"] },
  r3: { label: "3개월 수익률", head: ["3개월", "수익률"], order: "3개월 수익률 높은 순", unit: "%", of: (s) => s.return_3m, steps: ["50..", "20..", "0..", "..0", "..-20"] },
  r12: { label: "1년 수익률", head: ["1년", "수익률"], order: "1년 수익률 높은 순", unit: "%", of: (s) => s.return_12m, steps: ["100..", "50..", "0..", "..0", "..-30"] },
  per: share("저PER", "PER 낮은 순", "earnings", { korea: true }),
  pbr: share("저PBR", "PBR 낮은 순", "book", { korea: true }),
  roe: share("ROE", "ROE 높은 순", "roe", { korea: true }),
  growth: share("영업이익 증가율", "영업이익 증가율 높은 순", "growth", { korea: true }),
  foreign: share("외국인 지분율", "외국인 지분율 높은 순", "foreign", { korea: true }),
  dividend: share("배당수익률", "배당수익률 높은 순", "dividend"),
  size: { label: "시가총액 순위", head: ["시가총액", "순위"], order: "시가총액 큰 순", unit: "위", of: (s) => s.size, steps: ["..50", "..100", "..200", "..500", "501.."], low: true },
} satisfies Record<string, Measure>
export type MeasureKey = keyof typeof MEASURES
export const MEASURE_KEYS = Object.keys(MEASURES) as MeasureKey[]
export const measure = (key: MeasureKey): Measure => MEASURES[key]
export const known = (key: MeasureKey, market: Market) => market === "KR" || !measure(key).korea

/** Yes-or-no conditions about this site's own records, not the share's price. */
export const FLAGS = { reports: "학회 리포트가 있는 종목", idea: "전략이 보유하거나 살 종목" } as const
type Flag = keyof typeof FLAGS
export const FLAG_KEYS = Object.keys(FLAGS) as Flag[]

export const GROUPS: { label: string; keys: MeasureKey[] }[] = [
  { label: "주가", keys: ["rs", "rise", "high", "r1", "r3", "r12"] },
  { label: "기업", keys: ["per", "pbr", "roe", "growth", "foreign", "dividend", "size"] },
]
export type View = "trend" | "value"
export const VIEW_NAME = { trend: "수익률", value: { KR: "PER·배당", US: "배당·시가총액" } } as const
const COLUMNS: Record<View, MeasureKey[]> = {
  trend: ["rs", "rise", "r1", "r3", "r12", "high"],
  value: ["rs", "per", "pbr", "roe", "growth", "foreign", "dividend", "size"],
}

export type Range = { min: number | null; max: number | null }

/** "80..", "..30", "40..70": what a filter looks like in the address. Null when it is not one. */
export function parseRange(text: string | null | undefined): Range | null {
  const m = /^(-?\d+(?:\.\d+)?)?\.\.(-?\d+(?:\.\d+)?)?$/.exec(text ?? "")
  if (!m || (m[1] == null && m[2] == null)) return null
  const min = m[1] == null ? null : Number(m[1]), max = m[2] == null ? null : Number(m[2])
  return min != null && max != null && min > max ? null : { min, max }
}

export const rangeKey = ({ min, max }: Range) => `${min ?? ""}..${max ?? ""}`
export const inRange = (value: number | null, { min, max }: Range) => value != null && (min == null || value >= min) && (max == null || value <= max)

/** A filter in words: "RS 80 이상", "저PER 상위 30%", "시가총액 순위 200위 이내". */
export function rangeText(key: MeasureKey, { min, max }: Range): string {
  const { unit } = measure(key), n = (v: number) => `${v}${unit === "상위" ? "%" : unit}`
  const lead = unit === "상위" ? "상위 " : ""
  if (min != null && max != null) return `${lead}${min}~${n(max)}`
  if (min != null) return unit === "상위" ? `상위 ${n(min)} 밖` : unit === "위" ? `${n(min)}부터` : `${n(min)} ${key === "high" ? "이내" : "이상"}`
  return unit === "상위" ? `상위 ${n(max!)}` : unit === "위" ? `${n(max!)} 이내` : `${n(max!)} 이하`
}

export type Sort = { key: MeasureKey; desc: boolean }
export type Screen = {
  market: Market
  industry: string | null
  words: string
  ranges: Partial<Record<MeasureKey, Range>>
  flags: Flag[]
  sort: Sort
  view: View
  page: number // from 1
}

/** A measure's own order is best first. */
export const sortText = ({ key, desc }: Sort) => writeOrder({ key, turned: desc === !!measure(key).low })
export function parseSort(text: string | null, market: Market): Sort {
  const { key, turned } = readOrder(text, MEASURE_KEYS.filter((k) => known(k, market)), "rs")
  return { key, desc: !measure(key).low !== turned }
}

/** What the address asks for. Anything misspelled, or not known in this market, is as good as not there. */
export function readScreen(query: string): Screen {
  const q = new URLSearchParams(query), market = q.get("market") === "US" ? "US" : "KR"
  const ranges: Screen["ranges"] = {}
  for (const key of MEASURE_KEYS) {
    const range = known(key, market) ? parseRange(q.get(key)) : null
    if (range) ranges[key] = range
  }
  return {
    market, ranges, industry: q.get("industry") || null, words: q.get("q") ?? "", flags: FLAG_KEYS.filter((flag) => q.get(flag) === "1"),
    sort: parseSort(q.get("sort"), market), view: q.get("cols") === "value" ? "value" : "trend", page: Math.max(1, Math.floor(Number(q.get("page"))) || 1),
  }
}

/** A change to the address: null takes a value out. Every one of them starts the list again at its first page. */
export type Patch = Record<string, string | null>
const NO_CONDITIONS: Patch = Object.fromEntries([...MEASURE_KEYS, ...FLAG_KEYS, "page"].map((key) => [key, null]))
export const CLEAR: Patch = { ...NO_CONDITIONS, industry: null, q: null, sort: null, cols: null }

type Preset = { key: string; label: string; set: Partial<Record<MeasureKey, string>> & Partial<Record<Flag, "1">>; sort?: string; view?: View; korea?: true }
export const PRESETS: Preset[] = [
  { key: "high", label: "신고가에 가까운 강한 종목", set: { rs: "80..", high: "-10.." } },
  { key: "surge", label: "한 달 새 강해진 종목", set: { rise: "20.." }, sort: "rise" },
  { key: "value", label: "저PER·고ROE", set: { per: "..30", roe: "..30" }, sort: "per", view: "value", korea: true },
  { key: "report", label: "학회 리포트가 나온 강한 종목", set: { rs: "80..", reports: "1" } },
  { key: "large", label: "강한 대형주", set: { rs: "80..", size: "..200" } },
  { key: "dividend", label: "고배당주", set: { dividend: "..10" }, sort: "dividend", view: "value" },
]
export const presetPatch = (p: Preset): Patch => ({ ...NO_CONDITIONS, ...p.set, sort: p.sort ?? null, cols: p.view === "value" ? "value" : null })

type Conditions = Pick<Screen, "ranges" | "flags">
export const conditionCount = ({ ranges, flags }: Conditions) => Object.keys(ranges).length + flags.length
/** The preset whose conditions are exactly the ones in force. */
export const presetOf = (now: Conditions): Preset | null => PRESETS.find(({ set }) => Object.keys(set).length === conditionCount(now)
  && MEASURE_KEYS.every((k) => !set[k] || (now.ranges[k] && rangeKey(now.ranges[k]) === set[k])) && FLAG_KEYS.every((f) => !set[f] || now.flags.includes(f))) ?? null

/** Going to the other market keeps what can be asked there. */
export function toMarket(market: Market): Patch {
  return { market: market === "US" ? "US" : null, industry: null, at: null, page: null, ...(market === "US" && { sort: null, ...Object.fromEntries(MEASURE_KEYS.filter((k) => !known(k, "US")).map((k) => [k, null])) }) }
}

/** What this site itself knows about shares, by ticker (lib/marks.ts). */
export type Marks = Record<"reports" | "held" | "waiting", Set<string>>

export function compareStocks(a: Listed, b: Listed, { key, desc }: Sort): number {
  const { of } = measure(key), x = of(a), y = of(b)
  if (x !== y) return x == null ? 1 : y == null ? -1 : desc ? y - x : x - y
  return (b.rs ?? 0) - (a.rs ?? 0) || (a.ticker < b.ticker ? -1 : 1)
}

export function screened(stocks: Stock[], { market, industry, words, ranges, flags, sort }: Screen, marks: Marks): Stock[] {
  const word = words.trim().toLowerCase(), asked = MEASURE_KEYS.flatMap((key) => (ranges[key] ? [[measure(key).of, ranges[key]] as const] : []))
  const has: Record<Flag, (t: string) => boolean> = { reports: (t) => marks.reports.has(t), idea: (t) => marks.held.has(t) || marks.waiting.has(t) }
  return stocks.filter((s) => s.market === market && (!industry || s.industry === industry)
    && (!word || s.name.toLowerCase().includes(word) || s.ticker.toLowerCase().includes(word))
    && flags.every((flag) => has[flag](s.ticker)) && asked.every(([of, range]) => inRange(of(s), range)))
    .sort((a, b) => compareStocks(a, b, sort))
}

/** The columns of a view, and of whatever else the list is filtered or sorted by, so a reader sees why a share is there. */
export function columnsOf({ market, view, ranges, sort }: Pick<Screen, "market" | "view" | "ranges" | "sort">): MeasureKey[] {
  const own = COLUMNS[view], used = MEASURE_KEYS.filter((k) => !own.includes(k) && (ranges[k] || sort.key === k))
  return [...own, ...used].filter((k) => known(k, market))
}
