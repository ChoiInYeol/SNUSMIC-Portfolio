import {
  CalendarSchema, ClubsSchema, FactorySchema, GrowthSchema, IdeasSchema, LabSchema, MarketSchema, NavSchema, OverfitSchema, ReportsSchema, RsHistorySchema, SectorsSchema, StatsSchema,
  StocksSchema, StrategyPageSchema, TrendSchema, UniverseSchema,
} from "./schemas.ts"

/**
 * Every file in data/ and the schema it must match. lib/data.ts parses with this list when the site is built;
 * scripts/check-data.ts parses with it right after the export and fails on a file that is missing here.
 */
export const CONTRACT = {
  calendar: CalendarSchema, // read by the browser's own clock (lib/prices/session.ts), not through lib/data.ts
  clubs: ClubsSchema,
  factory: FactorySchema,
  growth: GrowthSchema,
  ideas: IdeasSchema,
  lab: LabSchema,
  market: MarketSchema,
  nav: NavSchema,
  overfit: OverfitSchema,
  reports: ReportsSchema,
  "rs-history": RsHistorySchema,
  sectors: SectorsSchema,
  stats: StatsSchema,
  stocks: StocksSchema,
  strategy: StrategyPageSchema,
  trend: TrendSchema,
  universe: UniverseSchema,
} as const
