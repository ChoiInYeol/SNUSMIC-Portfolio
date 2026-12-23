// The lists the browser downloads (reports, ranked shares, every share for the search) become static files: CDN assets,
// not prerendered routes read from Vercel's ISR cache (billed per 8 KB). lib/data.ts zod-parses the originals at build.
import { mkdirSync, readFileSync, writeFileSync } from "node:fs"

import { toColumns } from "../lib/columns.ts"
import { DOWNLOADS } from "../lib/downloads.ts"

mkdirSync(new URL("../public/data/", import.meta.url), { recursive: true })
for (const [file, list] of Object.entries(DOWNLOADS)) {
  const doc = JSON.parse(readFileSync(new URL(`../data/${file}.json`, import.meta.url), "utf8"))
  writeFileSync(new URL(`../public/data/${file}.json`, import.meta.url), JSON.stringify({ ...doc, [list]: toColumns(doc[list]) }))
}
