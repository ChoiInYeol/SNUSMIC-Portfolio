/**
 * How likely a sum is to be reached: thousands of lives put together from the months the lines have really had since 2020.
 * The months are drawn three in a row, so that a bad stretch stays one, and every line lives through the same ones. What a
 * strategy earned beyond its index is the least certain part, so it is also counted at half and at nothing; its swings stay.
 * The same method as verdict/research/bold.py.
 */
export type Plan = { /** Won. */ start: number; monthly: number; goal: number; years: number }
export const USUAL: Plan = { start: 100_000_000, monthly: 1_000_000, goal: 1_000_000_000, years: 10 }
export const LONGEST = 30 // years

/** When the tax on a gain is paid: each year for what is traded, once for an index fund that is held, never for a Korean one. */
type Tax = "yearly" | "sale" | "never"
const TAXES: Record<string, Tax> = { top3: "yearly", dual: "yearly", NASDAQ100: "sale", SP500: "sale", KOSPI: "never" }
const TAX = 0.22, FREE = 2_500_000 // of a year's gain on shares abroad above so many won

/** The part of a strategy's lead over its index that goes on. */
const LEADS = [1, 0.5, 0] as const
export type MonthLine = { key: string; name: string; /** The index its lead is counted from; an index has its own. */ index: string; /** Logarithm of each month's growth. */ months: number[] }
export type Odds = {
  /** % of the lives in which what is left after tax stood at the goal at the end of a month, and the month by which half of them did. */
  reached: number; half: number | null
  /** What is left after tax at the end: a tenth of the lives have less than `low`, half less than `mid`, a tenth more than `high`. */
  low: number; mid: number; high: number
  /** % of the lives that end with less than was paid in. */
  loss: number
}

const LIVES = 10_000, RUN = 3, SEED = 20_200_102

/** The growth of every finished month, from the first value on. */
export function monthsOf(dates: string[], values: number[]): number[] {
  const ends = dates.flatMap((day, i) => (dates[i + 1] && dates[i + 1]!.slice(0, 7) !== day.slice(0, 7) ? [i] : []))
  return ends.map((end, k) => Math.log(values[end]! / values[k ? ends[k - 1]! : 0]!))
}

/** Numbers from 0 to 1 that are the same on every machine (mulberry32), so that the page, the bot and a test agree. */
function dice(seed: number): () => number {
  let state = seed
  return () => {
    state = (state + 0x6d2b79f5) | 0
    let t = Math.imul(state ^ (state >>> 15), 1 | state)
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
    return ((t ^ (t >>> 14)) >>> 0) / 4_294_967_296
  }
}

/** For every life, which of the `past` months each of its months is. */
function draw(past: number, span: number): Uint16Array {
  const roll = dice(SEED), drawn = new Uint16Array(LIVES * span)
  for (let life = 0; life < LIVES; life++) {
    for (let t = 0; t < span; t += RUN) {
      const from = Math.floor(roll() * past)
      for (let k = t; k < Math.min(t + RUN, span); k++) drawn[life * span + k] = (from + k - t) % past
    }
  }
  return drawn
}

function live(months: number[], drawn: Uint16Array, { start, monthly, goal, years }: Plan, tax: Tax): Odds {
  const grow = Float64Array.from(months, Math.exp), span = 12 * years, ends = new Float64Array(LIVES), first = new Uint32Array(span), paid = start + monthly * span
  let loss = 0
  for (let life = 0, i = 0; life < LIVES; life++) {
    let worth = start, base = start, after = start, reached = false // base: what of `worth` is not a gain that is still to be taxed
    for (let t = 0; t < span; t++, i++) {
      worth = (worth + monthly) * grow[drawn[i]!]!
      base += monthly
      after = tax === "never" ? worth : worth - TAX * Math.max(worth - base - FREE, 0)
      if (!reached && after >= goal) { reached = true; first[t]!++ }
      if (tax === "yearly" && t % 12 === 11) worth = base = after
    }
    ends[life] = after
    if (after < paid) loss++
  }
  ends.sort()
  let reached = 0, half: number | null = null
  first.forEach((lives, t) => { reached += lives; if (half === null && reached >= LIVES / 2) half = t + 1 })
  const at = (share: number) => ends[Math.round(share * (LIVES - 1))]!
  return { reached: (100 * reached) / LIVES, half, low: at(0.1), mid: at(0.5), high: at(0.9), loss: (100 * loss) / LIVES }
}

const mean = (values: number[]) => values.reduce((sum, v) => sum + v, 0) / values.length

/** Each line's odds, one for each of LEADS; an index has no lead and one entry. `market`: the part of their own growth that the indices keep up. */
export function oddsOf(lines: MonthLine[], plan: Plan, market = 1): Record<string, Odds[]> {
  const drawn = draw(lines[0]!.months.length, 12 * plan.years)
  return Object.fromEntries(lines.map(({ key, index, months }) => {
    const home = mean(lines.find((l) => l.key === index)!.months), lead = mean(months) - home
    const lost = (key === index ? [1] : LEADS).map((kept) => (1 - kept) * lead + (1 - market) * home)
    return [key, lost.map((less) => live(months.map((m) => m - less), drawn, plan, TAXES[key]!))]
  }))
}

/** A chance in %, as it is told: of thousands of lives drawn by lot none is certain. */
export const chanceText = (chance: number) => (chance < 1 ? "1% 미만" : chance > 99 ? "99% 이상" : `${Math.round(chance)}%`)
/** 6년 4개월, 8개월, 7년. */
export const spanText = (months: number) => [months >= 12 && `${Math.floor(months / 12)}년`, months % 12 > 0 && `${months % 12}개월`].filter(Boolean).join(" ")
