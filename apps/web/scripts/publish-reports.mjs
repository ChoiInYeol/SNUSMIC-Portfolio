// The browser loads the full report list as a static file: a CDN asset, not a prerendered route read from
// Vercel's ISR cache (billed per 8 KB). Copied from data/reports.json, which lib/data.ts zod-parses at build.
import { copyFileSync, mkdirSync } from "node:fs"

mkdirSync(new URL("../public/data/", import.meta.url), { recursive: true })
copyFileSync(new URL("../data/reports.json", import.meta.url), new URL("../public/data/reports.json", import.meta.url))
