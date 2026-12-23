import type { Market } from "@/lib/schemas"

/** What can be quoted besides shares, by the key the site uses for it. The won's rate trades all day; it is asked for with the US market. */
export const INSTRUMENTS = {
  KOSPI: { symbol: "^KS11", name: "코스피", market: "KR" },
  KOSDAQ: { symbol: "^KQ11", name: "코스닥", market: "KR" },
  KODEX200: { symbol: "069500.KS", name: "KODEX 200", market: "KR" },
  KODEX150: { symbol: "229200.KS", name: "KODEX 코스닥150", market: "KR" },
  SP500: { symbol: "^GSPC", name: "S&P 500", market: "US" },
  NASDAQ100: { symbol: "^NDX", name: "나스닥 100", market: "US" },
  USDKRW: { symbol: "KRW=X", name: "원/달러", market: "US" },
} as const satisfies Record<string, { symbol: string; name: string; market: Market }>

export const MAX_KEYS = 40 // shares and instruments in one request to /api/quotes

export type InstrumentKey = keyof typeof INSTRUMENTS
export const isInstrument = (key: string): key is InstrumentKey => key in INSTRUMENTS
