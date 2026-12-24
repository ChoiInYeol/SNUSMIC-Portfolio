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
      key: z.enum(["all", "low", "mid", "high"]), label: z.string(), range: z.tuple([num, num]).optional(),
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
  costs: z.object({ sell_tax_pct: num, friction_pct: num, cash_yield_pct: num }),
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

export const MarketSchema = z.object({
  ...envelope,
  as_of_by_market: z.object({ KR: day, US: day }),
  industries: z.array(Industry).min(1),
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

const IdeaRecord = z.object({
  since: day.nullable(), scored: z.number().int(), avg_return_pct: maybe, avg_index_pct: maybe, beat: z.number().int(),
  picks: z.array(z.object({
    market, ticker: z.string(), name: z.string(), listed: day, status: z.enum(["waiting", "held", "sold"]),
    entry_date: day.nullable(), exit_date: day.nullable(), return_pct: maybe, index_pct: maybe,
  })),
})
export type IdeaRecord = z.infer<typeof IdeaRecord>
const IdeaItem = z.object({
  market, ticker: z.string(), name: z.string(), price: num.positive(), quote_date: day, reason: z.string(), weight_pct: num.positive(), rs: rs.nullable(),
  traded_krw: num.nullable(), // the middle day's trading value over 20 sessions
})

const Close = z.object({ day, close: num.positive() })
export type Close = z.infer<typeof Close>
const TwoCloses = z.tuple([Close, Close]) // the last one second

/** The strategy: what it holds, when it decides again, and what it has made. */
export const IdeasSchema = z.object({
  ...envelope,
  usdkrw: num.positive(),
  trend: z.object({ up: z.boolean(), next: day, gap: num, as_of: day, average: z.number().int(),
    parts: z.array(z.object({ up: z.boolean(), next: day })).min(1) }), // equal parts of the money, each decided on its own day
  decision: z.array(z.string()), // what to sell and buy, from the evening it is decided until Seoul has opened on it
  items: z.array(IdeaItem).min(1),
  waiting: z.array(IdeaItem), // what would be bought if the index were up today; empty while it is
  evidence: z.object({ start: day, cagr_pct: num, mdd_pct: num, index_cagr_pct: num, index_mdd_pct: num, low: num, high: num, made: day }),
  record: IdeaRecord,
  track: z.object({ since: day, dates: z.array(day), rule: z.array(num), basket: z.array(num), switch: z.array(num), index: z.array(num) }).nullable(), // % since the first published decision
  indices: z.object({ KOSPI: TwoCloses, KOSDAQ: TwoCloses, SP500: TwoCloses, NASDAQ100: TwoCloses, USDKRW: TwoCloses }),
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
  tried: z.number().int(), beat_index: z.number().int(),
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
  bootstrap: z.object({ gap: num, low: num, high: num }),
  passed: z.object({ neighbours: z.boolean(), pbo: z.boolean(), walk_forward: z.boolean(), bootstrap: z.boolean() }),
})
export type OverfitRule = z.infer<typeof OverfitRule>
export const OverfitSchema = z.object({
  ...envelope, pass: z.object({ neighbours: num, pbo: num, walk_forward: num, bootstrap: num }), rules: z.array(OverfitRule).min(1),
})

const TrendRow = z.object({
  key: z.enum(["rule", "cash", "fund", "always", "parked", "index"]), name: z.string(), cagr_pct: num, mdd_pct: num, gap: num, low: num, high: num,
})
export const TrendIndex = z.object({
  key: z.enum(["KOSPI200", "KOSDAQ150"]), name: z.string(), as_of: day, up: z.boolean(), decided: day, next: day, gap: num,
  chart: z.object({ dates: z.array(day).min(2), gap: z.array(num) }),
  shares: z.array(z.object({ ticker: z.string(), name: z.string(), rs })),
  test: z.object({
    start: day, end: day, invested_pct: num, switches: z.number().int(), rows: z.array(TrendRow).length(6), late_gap: num,
    sweep: z.object({ tried: z.number().int(), beat: z.number().int() }),
    years: z.array(z.object({ year: z.number().int(), rule: num, index: num, parked: num })),
    dates: z.array(day).min(2), on: z.array(z.number().int()), curves: z.object({ rule: z.array(num), index: z.array(num), parked: z.array(num) }),
  }),
})
export type TrendIndex = z.infer<typeof TrendIndex>
export const TrendSchema = z.object({
  ...envelope, indexes: z.array(TrendIndex).length(2), parked: z.array(z.object({ ticker: z.string(), name: z.string(), weight_pct: num.positive() })).min(1),
})

const Effect = z.object({ seen: num, later: num })
export const FactorySchema = z.object({
  ...envelope, tried: z.number().int(),
  effects: z.array(z.object({ group: z.string(), name: z.string(), lists: z.object({ REPORTS: Effect.optional(), KOSPI200: Effect.optional(), KOSDAQ150: Effect.optional() }) })).min(1),
  strategies: z.array(z.object({
    key: z.string(), name: z.string(), source: z.string(), idea: z.string(), universe: z.enum(["REPORTS", "KOSPI200", "KOSDAQ150"]), start: day, cut: day, tried: z.number().int(), made: day.nullable(),
    all_cagr: num, all_index_cagr: num, all_mdd: num, all_index_mdd: num, all_error: num, all_gap: num, all_timing: num, all_list: num, all_pick: num,
    later_gap: num, later_timing: num, later_list: num, later_pick: num,
    gates: z.object({ signal: z.boolean().nullable(), later: z.boolean().nullable(), neighbours: z.boolean().nullable(), walk: z.boolean().nullable(), sure: z.boolean().nullable() }),
  })).min(1),
})
export type Factory = z.infer<typeof FactorySchema>

const Windows = { seen: num, later: num, old: num }
const Beside = z.object({ cagr: num, index_cagr: num, mdd: num, index_mdd: num, gap: num })
const Era = z.object({ reports: num, hit: num, hold: num, target: num, trend: num })
export const GrowthSchema = z.object({
  ...envelope, since: day, settings: z.number().int(), runs: z.number().int(), tried: z.number().int(), kept: z.number().int(),
  periods: z.object({ seen: z.array(z.string()).length(2), later: z.array(z.string()).length(2), old: z.array(z.string()).length(2) }),
  average: z.object(Windows), agree: z.object({ later: num }),
  axes: z.array(z.object({ name: z.string(), values: z.array(z.string()) })),
  /** A way to combine the signals: `at` is its choice on each of the `axes`. */
  combos: z.array(z.object({ kind: z.enum(["setting", "start", "best"]), at: z.array(z.number().int()), ...Windows })).min(1),
  deciles: z.array(z.object(Windows)).length(10),
  goals: z.array(z.object({ name: z.string(), need: num, now: num.nullable(), reached: z.boolean() })),
  trials: z.array(z.object({ name: z.string(), t: num })),
  effects: z.array(z.object({ axis: z.string(), value: z.string(), chosen: z.boolean(), ...Windows })),
  bundle: z.object({ signals: z.number().int(), ...Windows }),
  strategies: z.array(z.object({ key: z.string(), name: z.string(), seen: Beside, later: Beside, old: Beside })).min(1),
  groups: z.array(z.object({ key: z.string(), name: z.string(), old: Era, new: Era })),
})
export type Growth = z.infer<typeof GrowthSchema>
