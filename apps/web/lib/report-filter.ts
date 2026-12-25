import type { Report } from "./schemas.ts"
import { RESULTS } from "./wall.ts"

/**
 * One set of filters for the wall and the table, as they stand in the address:
 * ?club=smic&industry=KR:조선&market=KR&now=multi.ten&peak=double&hit=yes&stance=sell&period=2023&q=에코
 */
export const FILTER_KEYS = ["period", "club", "industry", "market", "now", "peak", "hit", "stance", "q"] as const
export type FilterKey = (typeof FILTER_KEYS)[number]
export type Filters = Partial<Record<FilterKey, string>>

/** The industry a report's share belongs to, or null. */
export type IndustryOf = (r: Report) => string | null
export const industryKey = (market: string | null, name: string) => `${market}:${name}`
export const NO_INDUSTRY = "none"

export function readFilters(query: URLSearchParams): Filters {
  const out: Filters = {}
  for (const key of FILTER_KEYS) {
    const value = query.get(key)?.trim()
    if (value) out[key] = value
  }
  return out
}

const slugs = new Map(RESULTS.map((r) => [r.slug, r.key]))
const results = (value: string) => new Set(value.split(".").map((slug) => slugs.get(slug)))
/** Adds or takes away one result; the address keeps them coldest first. Null when none is left. */
export function toggleResult(value: string | undefined, slug: string): string | null {
  const held = new Set(value?.split("."))
  if (!held.delete(slug)) held.add(slug)
  return RESULTS.filter((r) => held.has(r.slug)).map((r) => r.slug).join(".") || null
}

const isYear = (period: string | undefined) => /^\d{4}$/.test(period ?? "")

/** Whether a report passes every filter. Without a period the table holds what is scored: reports since July 2019. */
export function matcher(f: Filters, industryOf: IndustryOf): (r: Report) => boolean {
  const now = f.now ? results(f.now) : null, peak = f.peak ? results(f.peak) : null
  const word = f.q?.toLowerCase().replace(/[ㄱ-ㅎㅏ-ㅣ]+$/, "") // a syllable still being typed finds nothing by itself
  const inPeriod: (r: Report) => boolean = f.period === "all" ? () => true
    : f.period === "archive" ? (r) => !r.modern
    : isYear(f.period) ? (r) => !!r.date?.startsWith(f.period!)
    : (r) => r.modern
  const inIndustry = (r: Report) => {
    const name = industryOf(r)
    return f.industry === NO_INDUSTRY ? !name : !!name && industryKey(r.market, name) === f.industry
  }
  return (r) => inPeriod(r)
    && (!f.club || r.club === f.club)
    && (!f.market || r.market === f.market)
    && (!f.industry || inIndustry(r))
    && (!now || now.has(r.bucket))
    && (!peak || peak.has(r.bucket_peak))
    && (!f.hit || r.target_hit === (f.hit === "yes"))
    && (!f.stance || r.stance === f.stance)
    && (!word || r.name.toLowerCase().includes(word) || r.ticker.toLowerCase().includes(word))
}

/** The filters that mean something on the wall, which holds only scored buy reports. */
export function wallFilters(f: Filters): Filters {
  const { stance: _, period, ...rest } = f
  return isYear(period) ? { ...rest, period } : rest
}

/** Filters that find something worth telling, for the current return. The label says what the reports have in common. */
export type Story = { label: string; filters: Filters; count: number }
const STORIES: Omit<Story, "count">[] = [
  { label: "10배 이상 오름", filters: { now: "ten" } },
  { label: "2배 올랐다가 지금은 손실", filters: { now: "wrecked.loss", peak: "double.multi.ten" } },
  { label: "목표가에 닿았다가 지금은 손실", filters: { now: "wrecked.loss", hit: "yes" } },
]
export const storiesOf = (rows: Report[]): Story[] => STORIES.map((s) => ({ ...s, count: rows.filter(matcher(s.filters, () => null)).length })).filter((s) => s.count > 0)
