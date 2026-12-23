import { download } from "@/lib/download"
import type { Stock } from "@/lib/schemas"

/** Like the report list (lib/report-rows.ts): the page holds the first rows, the browser fetches the rest when they are asked for. */
export const STOCK_PAGE = 20

export const loadStocks = (): Promise<Stock[]> => download("stocks").then((doc) => doc.stocks)
