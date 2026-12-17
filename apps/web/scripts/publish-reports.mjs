// The browser loads the full report and share lists as static files: CDN assets, not prerendered routes read from
// Vercel's ISR cache (billed per 8 KB). Copied from data/, which lib/data.ts zod-parses at build.
import { copyFileSync, mkdirSync } from "node:fs"

mkdirSync(new URL("../public/data/", import.meta.url), { recursive: true })
for (const name of ["reports.json", "stocks.json"]) {
  copyFileSync(new URL(`../data/${name}`, import.meta.url), new URL(`../public/data/${name}`, import.meta.url))
}
