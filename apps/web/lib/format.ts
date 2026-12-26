import { REPO_URL } from "./repository.ts"

const DASH = "–"

/** The number a reader sees: a loss of 0.04% is written 0.0%, and is then neither up nor down. */
export const rounded = (value: number, digits: number) => Number(value.toFixed(digits)) || 0 // -0 becomes 0

export function pct(value: number | null | undefined, digits = 1, signed = true): string {
  if (value == null) return DASH
  const seen = rounded(value, digits)
  return `${seen < 0 ? "-" : seen > 0 && signed ? "+" : ""}${num(Math.abs(seen), digits)}%`
}

export function num(value: number | null | undefined, digits = 0): string {
  if (value == null) return DASH
  return value.toLocaleString("ko-KR", { minimumFractionDigits: digits, maximumFractionDigits: digits })
}

export function price(value: number | null | undefined, market: string | null): string {
  if (value == null) return DASH
  return market === "US" ? `$${num(value, 2)}` : `${num(value)}원`
}

export function krw(value: number | null | undefined): string {
  if (value == null) return DASH
  const abs = Math.abs(value), sign = value < 0 ? "-" : ""
  if (abs >= 1e12) return `${sign}${num(abs / 1e12, 1)}조원`
  if (abs >= 1e8) return `${sign}${num(abs / 1e8, abs >= 1e10 ? 0 : 2)}억원`
  return abs >= 1e4 ? `${sign}${num(Math.round(abs / 1e4))}만원` : `${sign}${num(Math.round(abs))}원`
}

/** A gain or a loss: +957만원, -1,714만원. */
export function krwChange(value: number): string {
  const won = Math.round(value) || 0
  return `${won > 0 ? "+" : ""}${krw(won)}`
}

export function ratio(value: number | null | undefined, digits = 2): string {
  return value == null ? DASH : `${value.toFixed(digits)}배`
}

export function date(value: string | null | undefined): string {
  return value ? value.replaceAll("-", ".") : DASH
}

/** A gain as a multiple of the price paid, as investors say it: +2,733% is 28배. */
export function times(gain: number): string {
  const multiple = 1 + gain / 100
  return `${multiple >= 10 ? num(Math.floor(multiple)) : multiple.toFixed(1)}배`
}

export type Direction = "up" | "down" | "flat"
export function direction(value: number | null | undefined): Direction {
  if (value == null || value === 0) return "flat"
  return value > 0 ? "up" : "down"
}

export { REPO_URL }
export const textUrl = (path: string) => `${REPO_URL}/blob/main/${path.split("/").map(encodeURIComponent).join("/")}`
