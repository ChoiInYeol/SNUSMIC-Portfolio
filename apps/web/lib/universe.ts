import "server-only"

import universeJson from "@/data/universe.json"
import { CONTRACT } from "@/lib/contract"

// Apart from lib/data.ts so that the price routes load this file alone, not every page's data.
export const universeData = CONTRACT.universe.parse(universeJson)

const byTicker = new Map(universeData.shares.map((share) => [share.ticker, share]))
export const shareOf = (ticker: string) => byTicker.get(ticker)
