import type { TrendIndex } from "@/lib/schemas"

export const stateWord = (up: boolean) => (up ? "추세장" : "하락장")

/** 12월 30일 */
export function monthDay(day: string): string {
  const [, month, date] = day.split("-").map(Number)
  return `${month}월 ${date}일`
}

/** The last month end has passed without a decision: the market data stopped arriving. */
export const overdue = (index: Pick<TrendIndex, "next">, asOf: string) => index.next < asOf
