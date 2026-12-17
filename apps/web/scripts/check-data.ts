import { readFileSync } from "node:fs"

import { ClubsSchema, LabSchema, MarketSchema, OverfitSchema, ReportsSchema, StatsSchema, StocksSchema, StrategyPageSchema } from "../lib/schemas.ts"

const files = {
  "reports.json": ReportsSchema, "clubs.json": ClubsSchema, "stats.json": StatsSchema, "strategy.json": StrategyPageSchema,
  "market.json": MarketSchema, "stocks.json": StocksSchema, "lab.json": LabSchema, "overfit.json": OverfitSchema,
}
let failed = false
for (const [name, schema] of Object.entries(files)) {
  const result = schema.safeParse(JSON.parse(readFileSync(new URL(`../data/${name}`, import.meta.url), "utf8")))
  if (result.success) continue
  failed = true
  console.error(`${name}\n${result.error.issues.slice(0, 10).map((i) => `  ${i.path.join(".")}: ${i.message}`).join("\n")}`)
}
if (failed) process.exit(1)
console.log("web data ok")
