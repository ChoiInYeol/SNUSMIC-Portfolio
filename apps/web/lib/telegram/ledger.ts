import type { StrategyPage } from "@/lib/schemas"

export type Book = StrategyPage["portfolio"] & { strategy: string }
export const LEDGER_COMMANDS = ["/holdings", "/trades"] as const
export type LedgerCommand = (typeof LEDGER_COMMANDS)[number]
export type Cell = { text: string; pnl?: number }
export type Column = { label: string; width: number; numeric?: boolean }
export type LedgerTable = { title: string; columns: Column[]; rows: { id: string; cells: Cell[] }[]; empty: string }

export const SITE = "https://verdict-archive.vercel.app"
const RECENT_FILLS = 20
const clean = (s: string) => s.replace(/[—·\t\r\n]/g, " ")
const number = (v: number, digits = 0) => v.toLocaleString("en-US", { maximumFractionDigits: digits })
const signed = (v: number) => `${v >= 0 ? "+" : ""}${v.toFixed(2)}`
const text = (s: string): Cell => ({ text: clean(s) })
const profit = (v: number | null, percent = false): Cell =>
  v === null ? { text: "" } : { text: percent ? signed(v) : `${v > 0 ? "+" : ""}${number(Math.round(v))}`, pnl: v }
const price = (v: number | null, market: string): Cell =>
  text(v === null ? "" : `${market === "US" ? "$" : ""}${number(v, market === "US" ? 2 : 0)}`)
const company = (name: string, ticker: string) => text(`${name} (${ticker})`)
const col = (label: string, width: number, numeric = false): Column => ({ label, width, numeric })

/** The close behind each market's prices: Korea closes hours before New York. */
function closes(book: Book): string {
  const latest = (market: "KR" | "US") => book.positions.filter((p) => p.market === market).map((p) => p.quote_date).sort().at(-1)
  const [kr, us] = [latest("KR"), latest("US")], short = (day: string) => day.slice(5).replace("-", "/")
  return `${[kr && `한국 ${short(kr)}`, us && `미국 ${short(us)}`].filter(Boolean).join(", ") || short(book.as_of)} 종가`
}

export function ledgerSummary(book: Book): string {
  return `${closes(book)}, 평가액 ${number(book.nav_krw)}원, 수익률 ${signed(book.return_pct)}%, 현금 ${book.cash_weight_pct.toFixed(1)}%`
}

export function commandTable(command: LedgerCommand, book: Book): LedgerTable {
  if (command === "/trades") {
    return {
      title: "체결 내역", empty: "체결 내역 없음",
      columns: [col("체결일", 160), col("구분", 75), col("종목", 320), col("체결가", 130, true), col("수익률(%)", 125, true), col("사유", 150)],
      rows: book.fills.slice(0, RECENT_FILLS).map((f) => ({
        id: `${f.date}-${f.side}-${f.market}-${f.ticker}`,
        cells: [text(f.date), text(f.side === "buy" ? "매수" : "매도"), company(f.name, f.ticker), price(f.price, f.market), profit(f.return_pct, true), text(f.reason)],
      })),
    }
  }
  // What acts at the next open comes first: signals to buy, holdings to sell, then the closest to their stop.
  const distance = (p: Book["positions"][number]) => (p.exit_pending ? -1 : p.to_stop_pct ?? Infinity)
  return {
    title: "모델 보유", empty: "보유 종목 없음",
    columns: [col("종목", 320), col("비중(%)", 105, true), col("수익률(%)", 125, true), col("현재가", 130, true), col("손절가", 130, true), col("손절까지(%)", 150, true)],
    rows: [
      ...book.buy_candidates.map((b) => ({
        id: `buy-${b.market}-${b.ticker}`, cells: [company(b.name, b.ticker), text(""), text(""), text(""), text(""), text(b.funded ? "매수 대기" : "자금 없음")],
      })),
      ...[...book.positions].sort((a, b) => distance(a) - distance(b)).map((p) => ({
        id: `${p.market}-${p.ticker}`,
        cells: [company(p.name, p.ticker), { text: p.weight_pct.toFixed(1) }, profit(p.return_pct, true), price(p.price, p.market), price(p.stop, p.market),
          text(p.exit_pending ? "매도 대기" : p.to_stop_pct?.toFixed(1) ?? "")],
      })),
    ],
  }
}

export const ledgerUrl = () => `${SITE}/portfolio`

export function ledgerText(command: LedgerCommand, book: Book): string {
  const table = commandTable(command, book)
  return [table.title, ledgerSummary(book), "", table.columns.map((c) => c.label).join("\t"),
    ...table.rows.map((r) => r.cells.map((c) => c.text).join("\t")), ...(table.rows.length ? [] : [table.empty]),
    "", ledgerUrl()].join("\n")
}
