import { z } from "zod"

// Mirrors verdict/site/: a field is written there, described here and read by a page, in the same commit.
const day = z.iso.date()
const num = z.number().finite()
const maybe = num.nullable()
const market = z.enum(["KR", "US"])
const envelope = { as_of: day }

/** Weekdays on which an exchange is closed, and the days with other hours: when it opens and closes, in minutes of its own day. */
const UnusualDays = z.object({ closed: z.array(day), hours: z.record(day, z.tuple([z.number().int(), z.number().int()])) })
export const CalendarSchema = z.object({ KR: UnusualDays, US: UnusualDays })

export const BUCKETS = ["Wrecked", "Drawdown", "Positive", "Winner", "Double", "Multibagger", "Tenbagger", "No quote"] as const
const Bucket = z.enum(BUCKETS)
export type Bucket = (typeof BUCKETS)[number]

export const ReportSchema = z.object({
  id: z.string().regex(/^[0-9a-f]{12}$/),
  club: z.string(),
  date: day.nullable(),
  modern: z.boolean(),
  name: z.string(),
  ticker: z.string(),
  market: z.string().nullable(),
  stance: z.enum(["buy", "soft_buy", "sell"]),
  target: maybe,
  upside_pct: maybe,
  return_pct: maybe,
  alpha_pct: maybe,
  peak_pct: maybe,
  bucket: Bucket,
  bucket_peak: Bucket,
  target_hit: z.boolean().nullable(),
  days_to_target: z.number().int().nullable(),
  issue: z.string().nullable(),
  pdf_url: z.string().nullable(),
  text_path: z.string(),
})
export type Report = z.infer<typeof ReportSchema>

export const ReportsSchema = z.object({ ...envelope, reports: z.array(ReportSchema) })

export const ScoreSchema = z.object({
  reports: z.number().int(),
  with_target: z.number().int(),
  target_hits: z.number().int(),
  hit_rate_pct: maybe,
  win_rate_pct: maybe,
  median_return_pct: maybe,
  median_alpha_pct: maybe,
  median_return_1y_pct: maybe,
})
export type Score = z.infer<typeof ScoreSchema>

export const ClubSchema = z.object({
  key: z.string(),
  label: z.string(),
  first_date: day.nullable(),
  total_reports: z.number().int(),
  archive_reports: z.number().int(),
  score: ScoreSchema,
  yearly: z.array(ScoreSchema.extend({ year: z.number().int() })),
})

export const ClubsSchema = z.object({ ...envelope, all: ScoreSchema, clubs: z.array(ClubSchema) })

const Bin = z.object({ lo: maybe, hi: maybe, n: z.number().int(), success: z.number().int() })

export const StatsSchema = z.object({
  ...envelope,
  universe: z.object({
    n_reports: z.number().int(),
    n_by_tier: z.record(z.string(), z.number().int()),
    base_rate_pct: num,
  }),
  features: z.array(z.object({
    key: z.string(), label: z.string(), unit: z.string(), desc: z.string(),
  })),
  lift: z.record(z.string(), z.object({ bins: z.array(Bin) })),
  consensus: z.object({
    window_days: z.number().int(),
    groups: z.array(z.object({ label: z.string(), n: z.number().int(), success_pct: num })),
  }),
  event_study: z.object({
    horizon: z.number().int(),
    days: z.array(z.number().int()),
    groups: z.array(z.object({
      key: z.enum(["all", "low", "mid", "high"]), range: z.tuple([num, num]).optional(),
      n: z.array(z.number().int()), mean: z.array(num), median: z.array(num), lo: z.array(num), hi: z.array(num),
    })).length(4),
    year: z.object({ n: z.number().int(), mean: num, median: num, beat_pct: num, mean_without_top_decile: num }),
    histogram: z.object({ edges: z.array(num), counts: z.array(z.number().int()) }),
  }).superRefine((e, ctx) => {
    for (const g of e.groups) for (const series of [g.n, g.mean, g.median, g.lo, g.hi]) {
      if (series.length !== e.days.length) ctx.addIssue({ code: "custom", message: `event study ${g.key}: series length differs from days` })
    }
    if (e.histogram.counts.length !== e.histogram.edges.length) ctx.addIssue({ code: "custom", message: "histogram: one count per edge (the last is open-ended)" })
  }),
})
export type Stats = z.infer<typeof StatsSchema>

export const NavSchema = z.object({
  ...envelope,
  dates: z.array(day).min(2),
  lines: z.array(z.object({ key: z.string(), name: z.string(), kind: z.enum(["strategy", "index"]), values: z.array(num) })).min(1),
  costs: z.object({ sell_tax_pct: num, friction_pct: num }),
}).superRefine((doc, ctx) => {
  for (const line of doc.lines) if (line.values.length !== doc.dates.length) ctx.addIssue({ code: "custom", message: `${line.key}: one value per date` })
})
export type Nav = z.infer<typeof NavSchema>

export const STAGES = ["주도", "둔화", "개선", "부진"] as const
const Stage = z.enum(STAGES)
export type Stage = (typeof STAGES)[number]
export type Market = z.infer<typeof market>
const rs = num.min(0).max(100)

const Industry = z.object({
  market, name: z.string(), stage: Stage, stocks: z.number().int(), rs, rs_month_ago: rs,
  return_1m: maybe, return_3m: maybe,
  spread: z.array(rs),
  leaders: z.array(z.object({ ticker: z.string(), name: z.string(), rs })),
})
export type Industry = z.infer<typeof Industry>

/** One ETF for each sector. `rank` counts from the strongest; `rs` is where it would stand among the market's shares; returns hold distributions. */
const SectorFund = z.object({
  sector: z.string(), ticker: z.string(), name: z.string(), rank: z.number().int().positive(), rank_month_ago: z.number().int().positive().nullable(), rs,
  return_1m: num, return_3m: num, return_12m: num, close: num.positive(),
})
export type SectorFund = z.infer<typeof SectorFund>
const SectorFunds = z.object({ ...envelope, funds: z.array(SectorFund).min(1) })
export type SectorFunds = z.infer<typeof SectorFunds>

export const MarketSchema = z.object({
  ...envelope,
  as_of_by_market: z.object({ KR: day, US: day }),
  industries: z.array(Industry).min(1),
  funds: z.object({ KR: SectorFunds, US: SectorFunds }),
})

const rank = z.number().int().min(1).max(99).nullable() // percentile in the market: 99 is cheapest, most profitable, fastest growing…
const StockSchema = z.object({
  market, ticker: z.string(), name: z.string(), industry: z.string().nullable(), rs, rs_month_ago: rs.nullable(),
  rs_12m: rs.nullable(), rs_6m: rs.nullable(), rs_3m: rs.nullable(), rs_1m: rs.nullable(),
  size: z.number().int().positive().nullable(), // rank by market value, 1 is the largest
  earnings: rank, book: rank, roe: rank, growth: rank, foreign: rank, dividend: rank,
  return_1m: maybe, return_3m: maybe, return_12m: maybe, from_high: maybe,
})
export const StocksSchema = z.object({ ...envelope, stocks: z.array(StockSchema) })
export type Stock = z.infer<typeof StockSchema>

/** Every share with a page at /stocks/[ticker]. `symbol` is its name at Yahoo; null when it is no longer listed. */
const ShareSchema = z.object({
  market, ticker: z.string(), name: z.string(), industry: z.string().nullable(), symbol: z.string().nullable(), rs: rs.nullable(),
  reports: z.number().int().nonnegative(), since: day.nullable(), // the clubs' reports on it, and the date of the first
})
export const UniverseSchema = z.object({ ...envelope, shares: z.array(ShareSchema).min(1) })
export type Share = z.infer<typeof ShareSchema>

const weekly = z.array(maybe)
export const SectorsSchema = z.object({
  ...envelope,
  weeks: z.object({ KR: z.array(day), US: z.array(day) }), // the last session of every finished week
  all: z.object({ KR: weekly, US: weekly }), // index of every ranked share, equally weighted, 100 at the start
  industries: z.array(z.object({
    market, name: z.string(), rs: weekly, breadth: weekly, index: weekly, // median RS, % above the 50-day average, index
    score: ScoreSchema, // the clubs' buy reports on its shares
  })).min(1),
}).superRefine((doc, ctx) => {
  for (const g of doc.industries) for (const series of [g.rs, g.breadth, g.index]) {
    if (series.length !== doc.weeks[g.market].length) ctx.addIssue({ code: "custom", message: `${g.market} ${g.name}: series length differs from weeks` })
  }
})
export type Sector = z.infer<typeof SectorsSchema>["industries"][number]

/** Weekly RS per share: two digits a week, "00" for a week without a rank. */
export const RsHistorySchema = z.object({
  ...envelope, weeks: z.object({ KR: z.array(day), US: z.array(day) }), shares: z.record(z.string(), z.string().regex(/^(\d\d)+$/)),
})

const fund = z.enum(["KOSPI", "SP500", "NASDAQ100"]) // the index whose ETF a purchase is compared with
/** A share asked for on the close of `day` and bought at the next open: at which price, and what that has made up to its sale or the last close (`last`, in its own currency), beside the ETF bought at the same open. In won, after costs. */
const Bought = { day, entry_date: day.nullable(), price: num.positive().nullable(), return_pct: maybe, index: fund, index_pct: maybe }
const Purchase = z.object({ market, ticker: z.string(), name: z.string(), status: z.enum(["waiting", "held", "sold"]), exit_date: day.nullable(), last: num.positive().nullable(), ...Bought })
export type Purchase = z.infer<typeof Purchase>
const IdeaRecord = z.object({
  since: day.nullable(), scored: z.number().int(), avg_return_pct: maybe, avg_index_pct: maybe, beat: z.number().int(), picks: z.array(Purchase),
})
const IdeaItem = z.object({
  market, ticker: z.string(), name: z.string(), price: num.positive(), quote_date: day, reason: z.string(), weight_pct: num.positive(), rs: rs.nullable(),
  rank: z.number().int().positive().nullable(), gain_pct: maybe, // its place in the strategy's own order and the mean return behind it; null for a fund, and for a share that no longer qualifies
  traded_krw: num.nullable(), // the middle day's trading value over 20 sessions
  signal: z.object(Bought).nullable(), // its purchase, published or not: the first without a break since. Null for one that is not held
})
export type IdeaItem = z.infer<typeof IdeaItem>
/** What following a strategy has made since the first of what it holds now was bought, up to the last close, and the ETFs of its indexes meanwhile. */
const Earned = z.object({ day, entry_date: day, return_pct: num, indexes: z.array(z.object({ key: fund, return_pct: maybe })).length(2) })
export type Earned = z.infer<typeof Earned>
/** The shares sold within a year, each from its own purchase: how many, how many of them with a gain, the averages, and the last ones, the newest first. `day`: the first close that asked for one of them. */
const Sold = z.object({ day: day.nullable(), scored: z.number().int(), won: z.number().int(), avg_return_pct: maybe, avg_index_pct: maybe, picks: z.array(Purchase) })
export type Sold = z.infer<typeof Sold>

const Close = z.object({ day, close: num.positive() })
export type Close = z.infer<typeof Close>
const TwoCloses = z.tuple([Close, Close]) // the last one second

/** A country's index against the average that decides whether its shares may be held. */
const IndexState = z.object({ market, index: z.enum(["KOSPI", "SP500"]), up: z.boolean(), gap: num, as_of: day })
export type IndexState = z.infer<typeof IndexState>

/** For a rule that asks where the indexes stand. */
const Trend = z.object({
  average: z.number().int(),
  markets: z.array(IndexState).length(2), // Korea first
  parts: z.array(z.object({ next: day, stocks_pct: num.min(0).max(100) })).min(1), // equal parts of the money, each decided on its own day; the rest of a part is in the all-weather funds
})
export type Trend = z.infer<typeof Trend>

/** What was decided for one market, told until the session is over that it is meant for. */
const Trade = z.object({ market, day, lines: z.array(z.string()).min(1), sell: z.array(z.string()), buy: z.array(z.string()) }) // traded at the open of `day`; the shares that leave and join
export type Trade = z.infer<typeof Trade>

/** A followed strategy: what it holds, when it decides again, and what it has made. Its names and rules are in lib/strategies.ts. */
const Followed = z.object({
  as_of: day, // the last close of the market that decides
  next: day, // the close that decides next; one that is not after `as_of` is still to be decided
  trades: z.array(Trade), // the first open first
  news: z.string().nullable(), // what a strategy's first evenings have to say
  trend: Trend.nullable(),
  items: z.array(IdeaItem).min(1), // with the trades done
  signal: Earned.nullable(), // null until its first open, or without the price of a share it held
  leaving: z.array(Purchase), // held until the next open
  sold: Sold,
  waiting: z.array(IdeaItem), // the strongest not held, up to ten of each country it buys in; empty while the data for the ranks is missing
  evidence: z.object({ made: day, low: num }), // the day the rule was made, and the low end of what its yearly lead over its index may be
  record: IdeaRecord,
  track: z.object({ since: day, dates: z.array(day), values: z.array(num), indexes: z.array(z.object({ key: z.string(), values: z.array(num) })).length(2) }).nullable(), // % since the first published decision, in won and with dividends
})
export type Followed = z.infer<typeof Followed>
export const IdeasSchema = z.object({
  ...envelope,
  usdkrw: num.positive(),
  indices: z.object({ KOSPI: TwoCloses, KOSDAQ: TwoCloses, SP500: TwoCloses, NASDAQ100: TwoCloses, USDKRW: TwoCloses }),
  strategies: z.object({ top3: Followed, dual: Followed }),
})
export type Ideas = z.infer<typeof IdeasSchema>

const result = { cagr_pct: num, mdd_pct: num }
const RuleTest = z.object({
  start: day, rows: z.array(z.object({ key: z.string(), name: z.string(), rule: z.string(), ...result })),
})
const SlotTest = z.object({
  start: day,
  rows: z.array(z.object({ pile: z.string(), margin: z.string(), ...result })),
  index: z.object(result), breakout: z.object(result),
})
export type SlotTest = z.infer<typeof SlotTest>

export const LabSchema = z.object({
  ...envelope,
  costs: z.object({ sell_tax_pct: num, friction_pct: num }),
  rules: z.object({ KOSPI200: RuleTest, KOSDAQ150: RuleTest, US: RuleTest }),
  slots: z.object({ REPORTS: SlotTest, KOSPI200: SlotTest, KOSDAQ150: SlotTest, US: SlotTest }),
  reports: z.object({ n: z.number().int(), rho: num, p: num }),
})

const OverfitRule = z.object({
  key: z.string(), name: z.string(), index: z.string(), settings: z.number().int(), cagr: num, index_cagr: num,
  neighbours: z.object({ beat: num }),
  pbo: z.object({ below_median: num }),
  walk_forward: z.object({ plateau: num, index: num }),
  passed: z.object({ neighbours: z.boolean(), pbo: z.boolean(), walk_forward: z.boolean(), bootstrap: z.boolean() }),
})
export type OverfitRule = z.infer<typeof OverfitRule>
export const OverfitSchema = z.object({
  ...envelope, pass: z.object({ neighbours: num, pbo: num }), rules: z.array(OverfitRule).min(1),
})

const TrendRow = z.object({
  key: z.enum(["rule", "cash", "fund", "always", "parked", "index"]), name: z.string(), ...result,
})
export const TrendIndex = z.object({
  key: z.enum(["KOSPI200", "KOSDAQ150"]), name: z.string(), as_of: day, up: z.boolean(), decided: day, next: day, gap: num,
  chart: z.object({ dates: z.array(day).min(2), gap: z.array(num) }),
  shares: z.array(z.object({ ticker: z.string(), name: z.string(), rs })),
  test: z.object({
    start: day, end: day, invested_pct: num, switches: z.number().int(), rows: z.array(TrendRow).length(6),
    lucky: z.boolean(), // the rule's lead over the index may be chance
    sweep: z.object({ tried: z.number().int(), beat: z.number().int() }),
    years: z.array(z.object({ year: z.number().int(), rule: num, index: num, parked: num })),
    dates: z.array(day).min(2), on: z.array(z.number().int()), curves: z.object({ rule: z.array(num), index: z.array(num), parked: z.array(num) }),
  }),
})
export type TrendIndex = z.infer<typeof TrendIndex>
export const TrendSchema = z.object({
  ...envelope, indexes: z.array(TrendIndex).length(2), parked: z.array(z.object({ ticker: z.string(), name: z.string(), weight_pct: num.positive() })).min(1),
})

const whole = z.number().int()
const Gaps = { gap: num, years: z.array(num), states: z.array(num) }
const Calendar = {
  years: z.array(whole).min(1), index_years: z.array(num),
  states: z.array(z.object({ key: z.enum(["turned_up", "up", "turned_down", "down"]), name: z.string(), note: z.string(), months: whole, index: num })).length(4),
}
export const FactorySchema = z.object({
  ...envelope, tried: whole, learn_years: whole, pool: z.string(), ...Calendar,
  methods: z.array(z.object({ key: z.enum(["five", "three", "all", "alike", "top", "rule", "mix", "KOSPI", "SP500"]), name: z.string(), note: z.string(), cagr: num, mdd: num, ahead: whole, sure: z.boolean(), ...Gaps })).length(9),
  choice: z.object({ gap: num }),
  until: z.object({ year: whole, gap: num, files: z.array(z.object({ ahead: whole, of: whole })).length(4) }),
  curves: z.object({ dates: z.array(day).min(2), lines: z.array(z.object({ key: z.string(), name: z.string(), values: z.array(num) })).min(1) }),
  picks: z.array(z.object({ year: whole, setting: z.array(z.object({ name: z.string(), value: z.string(), signal: z.boolean() })), gap: num, out: z.object({ months: whole, index: num }) })).min(1),
  strategies: z.array(z.object({
    key: z.string(), name: z.string(), source: z.string(), idea: z.string(), pool: z.string(), made: day.nullable(), of: whole, worst: z.object({ year: whole, gap: num }), sure: z.boolean(),
    cagr: num, gap: num, ahead: whole, years: z.array(maybe), states: z.array(maybe),
  })).min(1),
})
export type Factory = z.infer<typeof FactorySchema>
export const GrowthSchema = z.object({
  ...envelope, settings: whole, pool: z.string(), until: whole, ...Calendar,
  all: z.object({ beat: num, years: z.array(num) }),
  axes: z.array(z.object({ name: z.string(), note: z.string(), values: z.array(z.string()) })).min(1),
  combos: z.array(z.object({ kind: z.enum(["setting", "rule", "picked"]), picked: z.array(whole), name: z.string(), at: z.array(whole), until: z.array(num).length(4), ...Gaps })).min(1),
  effects: z.array(z.object({ axis: z.string(), value: z.string(), against: z.string(), signal: z.boolean(), helped: whole, sure: z.boolean(), most: z.object({ year: whole, rest: num }), ...Gaps })).min(1),
})
export type Growth = z.infer<typeof GrowthSchema>
