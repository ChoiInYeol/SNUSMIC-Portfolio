import { z } from "zod"

// Mirrors verdict/site/. A field change there bumps SCHEMA_VERSION and changes this file in the same commit.
const SCHEMA = z.literal("1")
const day = z.iso.date()
const num = z.number().finite()
const maybe = num.nullable()
const market = z.enum(["KR", "US"])
const envelope = { schema_version: SCHEMA, as_of: day, generated_at: z.iso.datetime({ offset: true }) }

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

export const ReportsSchema = z.object({ ...envelope, modern_start: day, reports: z.array(ReportSchema) })

export const ScoreSchema = z.object({
  reports: z.number().int(),
  priced: z.number().int(),
  with_target: z.number().int(),
  target_hits: z.number().int(),
  hit_rate_pct: maybe,
  win_rate_pct: maybe,
  median_return_pct: maybe,
  median_alpha_pct: maybe,
  median_return_1y_pct: maybe,
  matured_1y: z.number().int(),
})
export type Score = z.infer<typeof ScoreSchema>

export const ClubSchema = z.object({
  key: z.string(),
  label: z.string(),
  first_date: day.nullable(),
  last_date: day.nullable(),
  total_reports: z.number().int(),
  archive_reports: z.number().int(),
  score: ScoreSchema,
  yearly: z.array(ScoreSchema.extend({ year: z.number().int() })),
})
export type Club = z.infer<typeof ClubSchema>

export const ClubsSchema = z.object({ ...envelope, modern_start: day, all: ScoreSchema, clubs: z.array(ClubSchema) })

const Bin = z.object({ label: z.string(), lo: maybe, hi: maybe, n: z.number().int(), success: z.number().int(), p_pct: num, lift: num })


export const StatsSchema = z.object({
  ...envelope,
  universe: z.object({
    n_reports: z.number().int(),
    n_by_tier: z.record(z.string(), z.number().int()),
    base_rate_pct: num,
    skipped_no_price: z.number().int(),
  }),
  features: z.array(z.object({
    key: z.string(), label: z.string(), unit: z.string(), desc: z.string(), n: z.number().int(),
    lift_spread: num,
  })),
  tier_order: z.array(z.string()),
  lift: z.record(z.string(), z.object({ n: z.number().int(), bins: z.array(Bin) })),
  consensus: z.object({
    window_days: z.number().int(), base_rate_pct: num, n_reports: z.number().int(),
    groups: z.array(z.object({ label: z.string(), n: z.number().int(), success_pct: num, lift: num, median_peak_pct: maybe })),
  }),
  event_study: z.object({
    horizon: z.number().int(),
    days: z.array(z.number().int()),
    groups: z.array(z.object({
      key: z.enum(["all", "low", "mid", "high"]), label: z.string(), range: z.tuple([num, num]).optional(),
      n: z.array(z.number().int()), mean: z.array(num), median: z.array(num), lo: z.array(num), hi: z.array(num),
    })).length(4),
    year: z.object({ n: z.number().int(), mean: num, median: num, beat_pct: num, lo: num, hi: num, skew: num, mean_without_top_decile: num }),
    week: z.object({ mean: num, lo: num, hi: num, n: z.number().int() }),
    upside_rank: z.object({ rho: num, p: num, n: z.number().int() }),
    histogram: z.object({ edges: z.array(num), counts: z.array(z.number().int()) }),
  }).superRefine((e, ctx) => {
    for (const g of e.groups) for (const series of [g.n, g.mean, g.median, g.lo, g.hi]) {
      if (series.length !== e.days.length) ctx.addIssue({ code: "custom", message: `event study ${g.key}: series length differs from days` })
    }
    if (e.histogram.counts.length !== e.histogram.edges.length) ctx.addIssue({ code: "custom", message: "histogram: one count per edge (the last is open-ended)" })
  }),
})
export type Stats = z.infer<typeof StatsSchema>

const Period = z.object({ start: day, end: day, total_return_pct: num, cagr_pct: num, sharpe: num, mdd_pct: num })

export const StrategySchema = z.object({
  key: z.string(),
  name: z.string(),
  family: z.string(),
  rule: z.string(),
  full: Period.extend({ trades: z.number().int(), win_rate_pct: maybe, avg_hold_days: maybe }),
  in_sample: Period,
  out_of_sample: Period,
  vs_dca: z.record(z.string(), num),
  deflated_significant: z.boolean(),
})
export type Strategy = z.infer<typeof StrategySchema>

const Position = z.object({
  ticker: z.string(), market, name: z.string(), entry_date: day, entry_price: num, price: num, quote_date: day,
  weight_pct: num, return_pct: num, pnl_krw: num, stop: maybe, to_stop_pct: maybe, exit_pending: z.boolean(),
})
const Account = z.object({
  id: z.string(), strategy: z.string(), live_since: day, as_of: day, stale: z.boolean(),
  principal_krw: num, nav_krw: num, pnl_krw: num, twr_pct: num,
  live: z.object({ start_nav_krw: num, contributions_krw: num, pnl_krw: num, twr_pct: num }),
  cash_krw: num, cash_weight_pct: num,
  positions: z.array(z.object({
    ticker: z.string(), market, name: z.string(), shares: num, price: num, value_krw: num, weight_pct: num,
    pnl_krw: num, return_pct: num, entry_date: day, stop: maybe, exit_pending: z.boolean(),
  })),
  orders: z.array(z.object({
    market, trading_day: day, basis_session: day,
    items: z.array(z.object({
      side: z.enum(["buy", "sell"]), ticker: z.string(), name: z.string(), shares: num, price: num, reason_code: z.string(), reason: z.string(),
    })),
  })),
  waiting: z.array(z.string()),
  next_contribution: z.object({ date: day, amount_krw: num, installment: z.number().int() }).nullable(),
})
export type Account = z.infer<typeof Account>
const Fill = z.object({
  date: day, side: z.enum(["buy", "sell"]), ticker: z.string(), market, name: z.string(), price: num,
  entry_date: day, entry_price: num, return_pct: maybe, pnl_krw: maybe, reason: z.string(),
})

export const StrategyPageSchema = z.object({
  ...envelope,
  headline: z.string(),
  periods: z.object({ in_sample: z.string(), out_of_sample: z.string() }),
  families: z.array(z.string()),
  strategies: z.array(StrategySchema).min(1),
  wealth: z.object({
    dates: z.array(day),
    contributed: z.array(num),
    benchmarks: z.record(z.string(), z.object({ label: z.string(), values: z.array(num) })),
    strategies: z.record(z.string(), z.array(num)),
  }),
  yearly: z.object({ years: z.array(z.number().int()), returns: z.record(z.string(), z.record(z.string(), num)) }),
  portfolio: z.object({
    strategy: z.string(), stale: z.boolean(),
    as_of: day, start: day, initial_krw: num, nav_krw: num, return_pct: num,
    stocks_weight_pct: num, parked_weight_pct: num, parking_name: z.string(), cash_weight_pct: num,
    usdkrw: num.positive().nullable(), // the rate its US shares were valued at; null when it holds none
    slots: z.object({ max_positions: z.number().int(), open: z.number().int(), available: z.number().int() }),
    positions: z.array(Position),
    buy_candidates: z.array(z.object({ ticker: z.string(), market, name: z.string(), basis_date: day.nullable(), reason: z.string() })),
    fills: z.array(Fill),
    fills_available: z.boolean(),
  }),
  account: Account.nullable(),
  forward: z.object({
    summary: z.object({
      n_signals: z.number().int(), n_tracking: z.number().int(), n_unavailable: z.number().int(), n_pending: z.number().int(),
      coverage_pct: maybe, avg_return_pct: maybe, win_rate_pct: maybe, best_pct: maybe, worst_pct: maybe,
      first_snapshot: day, last_snapshot: day, n_snapshots: z.number().int(),
    }),
    entries: z.array(z.object({
      signal_date: day, ticker: z.string(), market, name: z.string(), entry_date: day.nullable(), entry_price: maybe,
      current_price: maybe, return_pct: maybe, peak_pct: maybe, days: z.number().int(),
      status: z.enum(["tracking", "pending", "unavailable"]), trigger_schools: z.array(z.string()), headline_strategy: z.string(),
    })),
  }),
  robustness: z.object({
    as_of: day, strategy: z.string(), top5_positive_pnl_share_pct: num,
    scenarios: z.array(z.object({
      id: z.string(), kind: z.string(), excluded: z.array(z.string()), delay_sessions: z.number().int(),
      cagr_pct: num, sharpe: num, mdd_pct: num, oos_sharpe: num,
    })),
  }),
  costs: z.object({ sell_tax_pct: num, friction_pct: num, cash_yield_pct: num }),
}).superRefine((doc, ctx) => {
  const issue = (message: string) => ctx.addIssue({ code: "custom", message })
  const keys = new Set(doc.strategies.map((s) => s.key))
  if (!keys.has(doc.headline)) issue("headline is not among the strategies")
  if (!keys.has(doc.portfolio.strategy)) issue("the model book follows an unknown strategy")
  for (const key of keys) {
    if (doc.wealth.strategies[key]?.length !== doc.wealth.dates.length) issue(`wealth length differs for ${key}`)
  }
  for (const b of Object.values(doc.wealth.benchmarks)) if (b.values.length !== doc.wealth.dates.length) issue("benchmark length differs")
  const benches = Object.keys(doc.wealth.benchmarks).sort().join()
  for (const s of doc.strategies) if (Object.keys(s.vs_dca).sort().join() !== benches) issue(`vs_dca benchmarks differ for ${s.key}`)
  if (doc.account && !keys.has(doc.account.strategy)) issue("the account follows an unknown strategy")
  if (!doc.portfolio.stale && (doc.portfolio.as_of !== doc.as_of || doc.portfolio.strategy !== doc.headline)) issue("a current portfolio must match the signals date and headline")
})
export type StrategyPage = z.infer<typeof StrategyPageSchema>

/** One line of public/data/trades.json: a purchase the model book has sold again. The club is given by its key. */
export const ClosedTradeSchema = z.object({
  market, ticker: z.string(), name: z.string(), club: z.string(),
  bought: day, sold: day, days: z.number().int(), entry: num, exit: num, return_pct: num, pnl_krw: num,
})
export type ClosedTrade = z.infer<typeof ClosedTradeSchema>

export const NavSchema = z.object({
  ...envelope,
  dates: z.array(day).min(2),
  lines: z.array(z.object({ key: z.string(), name: z.string(), kind: z.enum(["strategy", "index"]), values: z.array(num) })).min(1),
  account: z.object({ dates: z.array(day), value: z.array(num), principal: z.array(num), live_since: day }).nullable(),
}).superRefine((doc, ctx) => {
  for (const line of doc.lines) if (line.values.length !== doc.dates.length) ctx.addIssue({ code: "custom", message: `${line.key}: one value per date` })
  if (doc.account && [doc.account.value, doc.account.principal].some((v) => v.length !== doc.account!.dates.length)) ctx.addIssue({ code: "custom", message: "account: one value per date" })
})
export type Nav = z.infer<typeof NavSchema>

export const STAGES = ["주도", "둔화", "개선", "부진"] as const
const Stage = z.enum(STAGES)
export type Stage = (typeof STAGES)[number]
export type Market = z.infer<typeof market>
const rs = num.min(0).max(100)

const Industry = z.object({
  market, name: z.string(), stage: Stage, stocks: z.number().int(), rs, rs_month_ago: rs,
  return_1m: maybe, return_3m: maybe, strong_pct: num,
  spread: z.array(rs),
  leaders: z.array(z.object({ ticker: z.string(), name: z.string(), rs })),
})
export type Industry = z.infer<typeof Industry>

export const MarketSchema = z.object({
  ...envelope,
  as_of_by_market: z.object({ KR: day, US: day }),
  industries: z.array(Industry).min(1),
  book: z.object({
    strategy: z.string(), as_of: day,
    positions: z.array(z.object({
      market, ticker: z.string(), name: z.string(), weight_pct: num, return_pct: num, rs: rs.nullable(), rs_month_ago: rs.nullable(),
      industry: z.string().nullable(), stage: Stage.nullable(),
    })),
  }),
})
export type BookPosition = z.infer<typeof MarketSchema>["book"]["positions"][number]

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
  since: day.nullable(), scored: z.number().int(), waiting: z.number().int(), avg_return_pct: maybe, avg_index_pct: maybe, beat: z.number().int(),
  picks: z.array(z.object({
    market, ticker: z.string(), name: z.string(), listed: day, status: z.enum(["waiting", "held", "sold"]),
    entry_date: day.nullable(), exit_date: day.nullable(), return_pct: maybe, index_pct: maybe,
  })),
})
export type IdeaRecord = z.infer<typeof IdeaRecord>
const IdeaItem = z.object({
  market, ticker: z.string(), name: z.string(), price: num.positive(), quote_date: day, stop: num.nonnegative().nullable(),
  reason: z.string(), weight_pct: num.positive(), rs: rs.nullable(), held: z.boolean(),
  traded_krw: num.nullable(), // the middle day's trading value over 20 sessions
})

export const IdeasSchema = z.object({
  ...envelope,
  strengths_as_of: z.object({ KR: day, US: day }), usdkrw: num.positive(), stop_pct: num,
  lists: z.array(z.object({
    key: z.enum(["signal", "steady", "KOSPI200", "KOSDAQ150"]),
    trend: z.object({ up: z.boolean(), decided: day, next: day, gap: num, as_of: day, average: z.number().int(),
      parts: z.array(z.object({ decided: day, up: z.boolean(), next: day })) }).nullable(), // equal parts of the money, each decided on its own day
    evidence: z.object({ start: day, end: day, cagr_pct: num, mdd_pct: num, index_cagr_pct: num, index_mdd_pct: num, low: num, high: num, made: day.nullable() }).nullable(),
    record: IdeaRecord.nullable(),
    decision: z.array(z.string()), // what to sell and buy, on the evening the month is decided and only then
    items: z.array(IdeaItem),
    waiting: z.array(IdeaItem), // what would be bought if the index were up today; empty while it is
  })).length(4),
  track: z.object({ since: day, dates: z.array(day), rule: z.array(num), basket: z.array(num), switch: z.array(num), index: z.array(num) }).nullable(), // % since the first published decision
  compared: z.array(z.object({ key: z.literal("reports"), record: IdeaRecord })), // rules no longer recommended from, still scored
})
export type Ideas = z.infer<typeof IdeasSchema>

const result = { cagr_pct: num, mdd_pct: num }
const RuleTest = z.object({
  start: day, end: day, rows: z.array(z.object({ key: z.string(), name: z.string(), rule: z.string(), ...result, t: maybe })),
})
const SlotTest = z.object({
  start: day, end: day,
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
export type Lab = z.infer<typeof LabSchema>

const OverfitRule = z.object({
  key: z.string(), name: z.string(), index: z.string(), end: day, settings: z.number().int(), cagr: num, index_cagr: num,
  neighbours: z.object({ n: z.number().int(), beat: num, median: num, worst: num }),
  pbo: z.object({ splits: z.number().int(), below_median: num, below_index: num }),
  walk_forward: z.object({ since: z.number().int(), plateau: num, index: num }),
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
  key: z.enum(["KOSPI200", "KOSDAQ150"]), name: z.string(), as_of: day, up: z.boolean(), decided: day, next: day, gap: num, decided_gap: num,
  chart: z.object({ dates: z.array(day).min(2), gap: z.array(num) }),
  shares: z.array(z.object({ ticker: z.string(), name: z.string(), rs })),
  test: z.object({
    start: day, end: day, invested_pct: num, switches: z.number().int(), rows: z.array(TrendRow).length(6), late_gap: num,
    sweep: z.object({ tried: z.number().int(), beat: z.number().int(), median_pct: num }),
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
  ...envelope, tried: z.number().int(), space: num,
  effects: z.array(z.object({ group: z.string(), name: z.string(), lists: z.object({ REPORTS: Effect.optional(), KOSPI200: Effect.optional(), KOSDAQ150: Effect.optional() }) })).min(1),
  strategies: z.array(z.object({
    key: z.string(), name: z.string(), source: z.string(), idea: z.string(), universe: z.enum(["REPORTS", "KOSPI200", "KOSDAQ150"]), start: day, cut: day, tried: z.number().int(), made: day.nullable(),
    all_cagr: num, all_index_cagr: num, all_mdd: num, all_gap: num, all_timing: num, all_list: num, all_pick: num,
    later_cagr: num, later_index_cagr: num, later_mdd: num, later_gap: num, later_timing: num, later_list: num, later_pick: num,
    gates: z.object({ signal: z.boolean().nullable(), later: z.boolean().nullable(), neighbours: z.boolean().nullable(), walk: z.boolean().nullable(), sure: z.boolean().nullable() }),
  })).min(1),
})
export type Factory = z.infer<typeof FactorySchema>

const Windows = { seen: num, later: num, old: num }
const Beside = z.object({ cagr: num, index_cagr: num, mdd: num, index_mdd: num, gap: num, timing: num, list: num, pick: num })
const Era = z.object({ reports: num, hit: num, peak: num, after: num, hold: num, target: num, trend: num })
const Place = { x: num, y: num, r: num, parent: z.number().int().nullable(), ...Windows }
/** A way to combine the signals (its choices as places in `axes`), or an idea tried on the grown strategy. */
const GrowthNode = z.union([
  z.object({ ...Place, kind: z.enum(["setting", "start", "best"]), at: z.array(z.number().int()), size: z.number().int(), steps: z.number().int(), alike: num }),
  z.object({ ...Place, kind: z.enum(["trial", "version"]), name: z.string(), t: num }),
])
export const GrowthSchema = z.object({
  ...envelope, since: day, settings: z.number().int(), links: z.number().int(), families_total: z.number().int(), runs: z.number().int(), tried: z.number().int(), kept: z.number().int(),
  periods: z.object({ seen: z.array(z.string()).length(2), later: z.array(z.string()).length(2), old: z.array(z.string()).length(2) }),
  average: z.object(Windows), agree: z.object({ later: num, old: num }), top: z.object(Windows),
  axes: z.array(z.object({ name: z.string(), values: z.array(z.string()) })), nodes: z.array(GrowthNode).min(1), bridges: z.array(z.tuple([z.number().int(), z.number().int(), z.number().int()])),
  families: z.array(z.object({ root: z.number().int(), share: num, tags: z.array(z.string()) })), covered: num,
  deciles: z.array(z.object(Windows)).length(10),
  goals: z.array(z.object({ name: z.string(), need: num, now: num.nullable(), reached: z.boolean() })),
  effects: z.array(z.object({ axis: z.string(), value: z.string(), chosen: z.boolean(), ...Windows })),
  bundles: z.array(z.object({ signals: z.number().int(), ...Windows })),
  strategies: z.array(z.object({ key: z.string(), name: z.string(), all: Beside, seen: Beside, later: Beside, old: Beside })).min(1),
  groups: z.array(z.object({ key: z.string(), name: z.string(), old: Era, new: Era })),
})
export type Growth = z.infer<typeof GrowthSchema>
