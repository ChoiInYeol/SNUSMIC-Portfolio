import type { StrategyPage } from "@/lib/schemas"

export type Book = StrategyPage["portfolio"] & { strategy: string }
export const LEDGER_COMMANDS = ["/status", "/holdings", "/signals", "/trades"] as const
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

export function ledgerSummary(book: Book): string {
  const regime = book.regime ? `${number(book.regime.kospi_close, 2)} / 200MA ${number(book.regime.kospi_ma200, 2)} ${book.regime.state}` : "자료 없음"
  return `평가 ${book.as_of}  |  평가액 ${number(book.nav_krw)}원  |  수익률 ${signed(book.return_pct)}%  |  보유 ${book.positions.length}종목  |  파킹 ${book.parked_weight_pct.toFixed(2)}%  |  현금 ${book.cash_weight_pct.toFixed(2)}%  |  KOSPI ${regime}`
}

export function commandTable(command: LedgerCommand, book: Book): LedgerTable {
  if (command === "/trades") {
    return {
      title: "최근 체결", empty: book.fills_available ? "체결 없음" : "이 전략은 리밸런싱과 부분 청산을 해서 체결 장부가 없음",
      columns: [col("체결일", 160), col("매매", 75), col("종목", 340), col("진입일", 160), col("매수가", 130, true), col("체결가", 130, true), col("실현손익(원)", 180, true), col("수익률(%)", 125, true)],
      rows: book.fills.slice(0, RECENT_FILLS).map((f) => ({
        id: `${f.date}-${f.side}-${f.market}-${f.ticker}`,
        cells: [text(f.date), text(f.side === "buy" ? "매수" : "매도"), company(f.name, f.ticker), text(f.entry_date),
          price(f.entry_price, f.market), price(f.price, f.market), profit(f.pnl_krw), profit(f.return_pct, true)],
      })),
    }
  }
  if (command === "/signals") {
    return {
      title: "매매 대기", empty: "매매 대기 없음",
      columns: [col("상태", 130), col("종목", 340), col("기준일", 160), col("현재가", 130, true), col("스탑", 130, true), col("스탑거리(%)", 140, true), col("사유", 320)],
      rows: [
        ...book.positions.filter((p) => p.exit_pending || (p.to_stop_pct !== null && p.to_stop_pct <= 3)).map((p) => ({
          id: `sell-${p.market}-${p.ticker}`,
          cells: [text(p.exit_pending ? "매도 대기" : "스탑 근접"), company(p.name, p.ticker), text(book.as_of), price(p.price, p.market),
            price(p.stop, p.market), text(p.to_stop_pct?.toFixed(2) ?? ""), text(p.exit_pending ? "종가 스탑 이탈, 다음 시가 청산" : "스탑까지 3% 이내")],
        })),
        ...book.buy_candidates.map((b) => ({
          id: `buy-${b.market}-${b.ticker}`,
          cells: [text("매수 대기"), company(b.name, b.ticker), text(b.basis_date ?? ""), text(""), text(""), text(""), text(b.reason)],
        })),
      ],
    }
  }
  return {
    title: "보유 원장", empty: "보유 주식 없음",
    columns: [col("종목", 340), col("진입일", 160), col("매수가", 130, true), col("현재가", 130, true), col("비중(%)", 105, true), col("평가손익(원)", 180, true), col("수익률(%)", 125, true), col("시세일", 160)],
    rows: book.positions.map((p) => ({
      id: `${p.market}-${p.ticker}`,
      cells: [company(p.name, p.ticker), text(p.entry_date), price(p.entry_price, p.market), price(p.price, p.market),
        { text: p.weight_pct.toFixed(2) }, profit(p.pnl_krw), profit(p.return_pct, true), text(p.quote_date)],
    })),
  }
}

export const ledgerUrl = () => `${SITE}/strategy#portfolio`

export function ledgerText(command: LedgerCommand, book: Book): string {
  const table = commandTable(command, book)
  return [table.title, book.strategy, ledgerSummary(book), "", table.columns.map((c) => c.label).join("\t"),
    ...table.rows.map((r) => r.cells.map((c) => c.text).join("\t")), ...(table.rows.length ? [] : [table.empty]),
    "", ledgerUrl()].join("\n")
}
