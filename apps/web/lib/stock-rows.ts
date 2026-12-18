import { StocksSchema, type Stock } from "@/lib/schemas"

/** Like the report list (lib/report-rows.ts): pages render the first rows, the browser fetches the rest once. */
export const STOCK_PAGE = 20

export type StockKey = "rs" | "rs_weighted" | "change" | "return_1m" | "return_3m" | "return_12m" | "from_high"

const value = (s: Stock, key: StockKey) => (key === "change" ? (s.rs_month_ago == null ? null : s.rs - s.rs_month_ago) : s[key])

export function compareStocks(a: Stock, b: Stock, key: StockKey, desc: boolean): number {
  const x = value(a, key), y = value(b, key)
  if (x == null || y == null) return x === y ? 0 : x == null ? 1 : -1
  return (desc ? y - x : x - y) || b.rs - a.rs
}

let loading: Promise<Stock[]> | null = null

export function loadStocks(): Promise<Stock[]> {
  loading ??= fetch("/data/stocks.json")
    .then((response) => {
      if (!response.ok) throw new Error(`share list: HTTP ${response.status}`)
      return response.json()
    })
    .then((json: unknown) => StocksSchema.parse(json).stocks)
    .catch((error: unknown) => {
      loading = null // let the next mount retry
      throw error
    })
  return loading
}
