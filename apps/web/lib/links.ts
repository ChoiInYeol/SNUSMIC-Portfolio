import type { Market } from "@/lib/schemas"

/** Addresses of the pages made from data, spelled in one place. */
export const stockPath = (ticker: string) => `/stocks/${encodeURIComponent(ticker)}`
export const industryPath = (market: Market, name: string) => `/market/${market.toLowerCase()}/${encodeURIComponent(name)}`
