// The lists the browser downloads (reports, ranked shares, every share for the search) become static files: CDN assets,
// not prerendered routes read from Vercel's ISR cache (billed per 8 KB). lib/data.ts zod-parses the originals at build.
import { mkdirSync, readFileSync, writeFileSync } from "node:fs"

import { toColumns } from "../lib/columns.ts"
import { DOWNLOADS } from "../lib/downloads.ts"
import { closedTrades, TRADES_FILE } from "../lib/trades.ts"

const read = (file: string) => JSON.parse(readFileSync(new URL(`../data/${file}.json`, import.meta.url), "utf8"))
const write = (file: string, doc: unknown) => writeFileSync(new URL(`../public/data/${file}.json`, import.meta.url), JSON.stringify(doc))

mkdirSync(new URL("../public/data/", import.meta.url), { recursive: true })
const docs = Object.fromEntries(Object.keys(DOWNLOADS).map((file) => [file, read(file)]))
for (const [file, list] of Object.entries(DOWNLOADS)) write(file, { ...docs[file], [list]: toColumns(docs[file][list]) })

const names = new Map<string, string>(docs.universe.shares.map((s: { ticker: string; name: string }) => [s.ticker, s.name]))
write(TRADES_FILE, toColumns(closedTrades(read("strategy").portfolio.fills, docs.reports.reports, (ticker) => names.get(ticker))))
