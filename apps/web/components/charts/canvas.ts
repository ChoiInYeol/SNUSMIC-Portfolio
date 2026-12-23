import { ColorType, CrosshairMode, TickMarkType, type ChartOptions, type DeepPartial, type Time } from "lightweight-charts"

import { ink } from "./ink"

export { ink, useThemeClass } from "./ink"

/**
 * What every TradingView chart on the site shares: theme colours, Korean dates, and manners inside a scrolling page.
 * Import only from modules that are loaded on demand (next/dynamic), so pages do not carry the library.
 */

/** The library's time in any of its forms as YYYY-MM-DD. */
export function isoDay(time: Time): string {
  if (typeof time === "string") return time
  if (typeof time === "number") return new Date(time * 1000).toISOString().slice(0, 10)
  return `${time.year}-${String(time.month).padStart(2, "0")}-${String(time.day).padStart(2, "0")}`
}

function tick(time: Time, type: TickMarkType): string {
  const [year, month, day] = isoDay(time).split("-")
  return type === TickMarkType.Year ? year! : type === TickMarkType.Month ? `${Number(month)}월` : `${Number(month)}.${Number(day)}`
}

/** How a scale writes its values, and its ticks without the zeros after the point: 25배 and 2.5배, not 25.0배 and 2.50배. */
export const written = (formatter: (value: number) => string, minMove = 0.01) => ({
  type: "custom" as const, formatter, minMove,
  tickmarksFormatter: (values: readonly number[]) => values.map((value) => formatter(value).replace(/(\.\d*[1-9])0+(?=\D*$)|\.0+(?=\D*$)/, "$1")),
})

/** Dragging sideways moves the chart; the wheel and an upward swipe keep scrolling the page. */
export function baseOptions(): DeepPartial<ChartOptions> {
  return {
    autoSize: true,
    layout: {
      background: { type: ColorType.Solid, color: "transparent" }, textColor: ink("--muted-foreground"), fontSize: 11,
      fontFamily: getComputedStyle(document.body).fontFamily, panes: { separatorColor: ink("--border"), separatorHoverColor: ink("--border"), enableResize: false },
    },
    grid: { vertLines: { visible: false }, horzLines: { color: ink("--border", 0.7) } },
    rightPriceScale: { borderVisible: false, entireTextOnly: true },
    timeScale: { borderVisible: false, fixLeftEdge: true, fixRightEdge: true, lockVisibleTimeRangeOnResize: true, minBarSpacing: 0.05, tickMarkFormatter: tick },
    crosshair: { mode: CrosshairMode.Magnet, vertLine: { color: ink("--muted-foreground", 0.6), labelBackgroundColor: ink("--muted-foreground") }, horzLine: { visible: false, labelVisible: false } },
    localization: { locale: "ko-KR", timeFormatter: (time: Time) => isoDay(time).replaceAll("-", ".") },
    handleScroll: { mouseWheel: false, pressedMouseMove: true, horzTouchDrag: true, vertTouchDrag: false },
    handleScale: { mouseWheel: false, pinch: true, axisPressedMouseMove: { time: true, price: false }, axisDoubleClickReset: true },
  }
}
