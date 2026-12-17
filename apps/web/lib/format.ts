const DASH = "–"

export function pct(value: number | null | undefined, digits = 1, signed = true): string {
  if (value == null) return DASH
  const text = Math.abs(value).toFixed(digits)
  if (!signed) return `${value < 0 ? "-" : ""}${text}%`
  return `${value > 0 ? "+" : value < 0 ? "-" : ""}${text}%`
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
  const abs = Math.abs(value)
  const sign = value < 0 ? "-" : ""
  if (abs >= 1e8) return `${sign}${(abs / 1e8).toFixed(2)}억원`
  if (abs >= 1e4) return `${sign}${Math.round(abs / 1e4).toLocaleString("ko-KR")}만원`
  return `${sign}${Math.round(abs).toLocaleString("ko-KR")}원`
}

export function ratio(value: number | null | undefined, digits = 2): string {
  return value == null ? DASH : `${value.toFixed(digits)}배`
}

/** Growth of 1: 12.3배, 0.45배, 0.003배. */
export function times(value: number): string {
  return `${value.toLocaleString("ko-KR", { maximumFractionDigits: value < 0.1 ? 3 : value < 1 ? 2 : 1 })}배`
}

export function date(value: string | null | undefined): string {
  return value ? value.replaceAll("-", ".") : DASH
}

export type Direction = "up" | "down" | "flat"
export function direction(value: number | null | undefined): Direction {
  if (value == null || value === 0) return "flat"
  return value > 0 ? "up" : "down"
}

export const REPO_URL = "https://github.com/ChoiInYeol/SNUSMIC-Portfolio"
export const textUrl = (path: string) => `${REPO_URL}/blob/main/${path.split("/").map(encodeURIComponent).join("/")}`
