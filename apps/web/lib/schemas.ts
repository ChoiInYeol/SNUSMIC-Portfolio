import { z } from "zod"

// Mirrors scripts/export_web.py. A field change there bumps SCHEMA_VERSION and changes this file in the same commit.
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
const Spread = z.object({ n: z.number().int(), median: maybe, q1: maybe, q3: maybe, p10: maybe, p90: maybe })

export const StatsSchema = z.object({
  ...envelope,
  universe: z.object({
    n_reports: z.number().int(),
    n_by_tier: z.record(z.string(), z.number().int()),
    base_rate_pct: num,
    success_def: z.string(),
    criteria: z.string(),
    skipped_no_price: z.number().int(),
    coverage_caveat: z.string(),
  }),
  features: z.array(z.object({
    key: z.string(), label: z.string(), unit: z.string(), desc: z.string(), n: z.number().int(),
    monotone: z.boolean(), direction: z.number().int(), lift_spread: num, best_bin_lift: num, is_top: z.boolean(),
  })),
  tier_order: z.array(z.string()),
  tier_stats: z.record(z.string(), z.record(z.string(), Spread)),
  lift: z.record(z.string(), z.object({ n: z.number().int(), bins: z.array(Bin) })),
  top_factors: z.array(z.object({
    key: z.string(), label: z.string(), unit: z.string(), direction: z.number().int(), monotone: z.boolean(),
    threshold: num, cond: z.enum([">=", "<="]), lift_spread: num, best_bin_lift: num,
  })),
  logit: z.object({
    n: z.number().int(), auc_in_sample: num, note: z.string(),
    coefs: z.array(z.object({ key: z.string(), label: z.string(), coef: num })),
  }),
  candidates: z.array(z.object({
    ticker: z.string(), market, name: z.string(), school: z.string(), schools: z.array(z.string()),
    report_date: day, age_days: z.number().int(), tier_now: z.string(), stated_upside_pct: maybe,
    return_since_pct: maybe, score: z.number().int(),
    checks: z.array(z.object({ key: z.string(), value: maybe, pass: z.boolean() })),
    price_as_of: day, stale_price: z.boolean(),
  })),
  consensus: z.object({
    window_days: z.number().int(), base_rate_pct: num, n_reports: z.number().int(), note: z.string(),
    groups: z.array(z.object({
      label: z.string(), n: z.number().int(), success_pct: num, lift: num, median_peak_pct: maybe, median_latest_pct: maybe,
    })),
    episodes: z.array(z.object({
      ticker: z.string(), name: z.string(), report_date: day, school: z.string(), n_schools: z.number().int(),
      tier: z.string(), peak_pct: maybe, latest_pct: maybe,
    })),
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
const Verdict = z.enum(["SOTA", "채택"])

export const StrategySchema = z.object({
  key: z.string(),
  name: z.string(),
  family: z.string(),
  rule: z.string(),
  verdict: Verdict,
  verdict_reason: z.string(),
  full: Period.extend({ trades: z.number().int(), win_rate_pct: maybe, avg_hold_days: maybe }),
  in_sample: Period,
  out_of_sample: Period,
  low_cost_cagr_pct: num,
  vs_dca: z.record(z.string(), num),
  top_decile_pnl_share_pct: num,
  best_trade: z.object({ name: z.string().nullable(), return_pct: maybe }),
  dsr: num,
  deflated_significant: z.boolean(),
  walkforward: z.object({
    windows: z.number().int(), positive_pct: num, beat_kospi_pct: num, median_sharpe: num, worst_return_pct: num,
  }).nullable(),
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
    schedule: z.string(),
  }),
  yearly: z.object({ years: z.array(z.number().int()), returns: z.record(z.string(), z.record(z.string(), num)) }),
  walkforward: z.array(z.object({ start: day, end: day, return_pct: num, kospi_return_pct: num, sharpe: num, oos: z.boolean() })),
  portfolio: z.object({
    strategy: z.string(), stale: z.boolean(),
    as_of: day, start: day, initial_krw: num, nav_krw: num, return_pct: num,
    stocks_weight_pct: num, parked_weight_pct: num, parking_name: z.string(), cash_weight_pct: num,
    slots: z.object({ max_positions: z.number().int(), open: z.number().int(), available: z.number().int() }),
    regime: z.object({ applies: z.boolean(), state: z.enum(["ON", "OFF"]), kospi_close: num, kospi_ma200: num, note: z.string() }).nullable(),
    positions: z.array(Position),
    buy_candidates: z.array(z.object({ ticker: z.string(), market, name: z.string(), basis_date: day.nullable(), reason: z.string() })),
    fills: z.array(Fill),
    fills_available: z.boolean(),
  }),
  account: Account.nullable(),
  forward: z.object({
    method: z.string(),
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
    as_of: day, strategy: z.string(), method: z.string(), top5_positive_pnl_share_pct: num,
    scenarios: z.array(z.object({
      id: z.string(), kind: z.string(), excluded: z.array(z.string()), delay_sessions: z.number().int(),
      cagr_pct: num, sharpe: num, mdd_pct: num, oos_sharpe: num,
    })),
  }),
  notes: z.object({
    sharpe: z.string(), verdict_rules: z.string(), deflated_sharpe: z.string(), overfitting: z.string(), costs: z.string(), low_cost_label: z.string(), fx: z.string(),
  }),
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

export const StocksSchema = z.object({
  ...envelope,
  stocks: z.array(z.object({
    market, ticker: z.string(), name: z.string(), industry: z.string().nullable(), rs, rs_month_ago: rs.nullable(),
    rs_weighted: rs.nullable(), rs_12m: rs.nullable(), rs_6m: rs.nullable(), rs_3m: rs.nullable(), rs_1m: rs.nullable(),
    return_1m: maybe, return_3m: maybe, return_12m: maybe, from_high: maybe,
  })),
})
export type Stock = z.infer<typeof StocksSchema>["stocks"][number]

export const IdeasSchema = z.object({
  ...envelope,
  strengths_as_of: z.object({ KR: day, US: day }), usdkrw: num.positive(), stop_pct: num,
  lists: z.array(z.object({
    key: z.enum(["signal", "reports", "us"]), weight_pct: num.positive(),
    evidence: z.object({ start: day, end: day, cagr_pct: num, mdd_pct: num, index_cagr_pct: num, index_mdd_pct: num }).nullable(),
    record: z.object({
      since: day.nullable(), scored: z.number().int(), waiting: z.number().int(), avg_return_pct: maybe, avg_index_pct: maybe, beat: z.number().int(),
      picks: z.array(z.object({
        market, ticker: z.string(), name: z.string(), listed: day, status: z.enum(["waiting", "held", "sold"]),
        entry_date: day.nullable(), exit_date: day.nullable(), return_pct: maybe, index_pct: maybe,
      })),
    }).nullable(),
    items: z.array(z.object({
      market, ticker: z.string(), name: z.string(), price: num.positive(), quote_date: day, stop: num.nonnegative(),
      reason: z.string(), rs: rs.nullable(), held: z.boolean(),
    })),
  })).length(3),
})
export type Ideas = z.infer<typeof IdeasSchema>

const curves = { dates: z.array(day), lines: z.record(z.string(), z.array(num)) }
const aligned = (t: { dates: string[]; lines: Record<string, number[]>; rows: { key: string }[] }) =>
  t.rows.every((r) => r.key in t.lines) && Object.values(t.lines).every((line) => line.length === t.dates.length)
const RuleTest = z.object({
  start: day, end: day, shares: z.number().int(), ...curves,
  rows: z.array(z.object({
    key: z.string(), name: z.string(), rule: z.string(), cagr_pct: num, low_cost_cagr_pct: num, mdd_pct: num, sharpe: num,
    gap_month_pct: maybe, t: maybe, beat_years: z.tuple([z.number().int(), z.number().int()]), turnover_pct: num,
  })),
  dropped: z.array(z.object({ name: z.string(), cagr_pct: num })),
}).refine(aligned, "every rule needs a curve as long as the dates")
export type RuleTest = z.infer<typeof RuleTest>
const SlotTest = z.object({
  start: day, end: day, ...curves,
  rows: z.array(z.object({
    key: z.string(), pile: z.string(), margin: z.string(), cagr_pct: num, low_cost_cagr_pct: num, mdd_pct: num, sharpe: num,
    halves_pct: z.tuple([num, num]), names: num, largest_pct: num, turnover_pct: num, shaken_pct: z.tuple([num, num]), wins: z.number().int(),
  })),
  dropped: z.array(z.object({ pile: z.string(), margin: z.string(), cagr_pct: num })),
  index: z.object({ cagr_pct: num, mdd_pct: num, sharpe: num }),
  breakout: z.object({
    cagr_pct: num, low_cost_cagr_pct: num, mdd_pct: num, sharpe: num, halves_pct: z.tuple([num, num]), names: num,
    turnover_pct: num, shaken_pct: z.tuple([num, num]), wins: z.number().int(),
  }),
  grid: z.array(z.object({ slots: z.number().int(), pile: z.string(), margin: z.string(), cagr_pct: maybe })), // null: at or below the index
}).refine(aligned, "every policy needs a curve as long as the dates")
export type SlotTest = z.infer<typeof SlotTest>

export const LabSchema = z.object({
  ...envelope,
  costs: z.object({ sell_tax_pct: num, friction_pct: num, low_friction_pct: num }),
  rules: z.object({ KR: RuleTest, US: RuleTest }),
  slots: z.object({ REPORTS: SlotTest, KR: SlotTest, US: SlotTest }),
  draws: z.object({ n: z.number().int(), left_out_pct: num }),
  reports: z.object({
    days: z.array(z.number().int()), n: z.number().int(), rho: num, p: num,
    groups: z.array(z.object({
      label: z.string(), tickers: z.number().int(), beat_pct: num,
      n: z.array(z.number().int()), mean: z.array(num), median: z.array(num), lo: z.array(num), hi: z.array(num),
    })).length(3),
  }).refine((r) => r.groups.every((g) => [g.n, g.mean, g.median, g.lo, g.hi].every((s) => s.length === r.days.length)), "series length differs from days"),
})
export type Lab = z.infer<typeof LabSchema>

const grid = z.array(z.array(num))
const OverfitRule = z.object({
  key: z.string(), name: z.string(), index: z.string(), krw: z.boolean(), start: day, end: day, settings: z.number().int(),
  axes: z.array(z.object({ key: z.string(), name: z.string(), values: z.array(z.string()), used: z.number().int() })).min(2),
  cagr: num, mdd: num, index_cagr: num, best: num, best_at: z.array(z.number().int()), median: num, rank: num, beat: num,
  neighbours: z.object({ n: z.number().int(), beat: num, median: num, worst: num }),
  pbo: z.object({ splits: z.number().int(), below_median: num, below_index: num }),
  walk_forward: z.object({ since: z.number().int(), peak: num, plateau: num, fixed: num, median: num, index: num }),
  bootstrap: z.object({ gap: num, low: num, high: num }),
  passed: z.object({ neighbours: z.boolean(), pbo: z.boolean(), walk_forward: z.boolean(), bootstrap: z.boolean() }),
  maps: z.array(z.object({ axes: z.tuple([z.number().int(), z.number().int()]), base: grid, median: grid, beat: grid, mdd: grid })),
}).refine((r) => r.maps.length === (r.axes.length * (r.axes.length - 1)) / 2 && r.maps.every(({ axes: [a, b], ...m }) =>
  [m.base, m.median, m.beat, m.mdd].every((g) => g.length === r.axes[a]?.values.length && g.every((row) => row.length === r.axes[b]?.values.length))),
  "every pair of settings needs a map of its size")
export type OverfitRule = z.infer<typeof OverfitRule>
export const OverfitSchema = z.object({
  ...envelope, pass: z.object({ neighbours: num, pbo: num, walk_forward: num, bootstrap: num }), rules: z.array(OverfitRule).min(1),
})
