import { ColorType, CrosshairMode, TickMarkType, type ChartOptions, type DeepPartial, type Time } from "lightweight-charts"
import { useSyncExternalStore } from "react"

/**
 * What every TradingView chart on the site shares: theme colours, Korean dates, and manners inside a scrolling page.
 * Import only from modules that are loaded on demand (next/dynamic), so pages do not carry the library.
 */

function onTheme(notify: () => void) {
  const watcher = new MutationObserver(notify)
  watcher.observe(document.documentElement, { attributeFilter: ["class"] })
  return () => watcher.disconnect()
}

/**
 * Changes once the theme's class is on the page, so colours read then are the new ones. The theme provider's own state
 * changes a moment earlier: a chart redrawn on that keeps the old colours.
 */
export const useThemeClass = () => useSyncExternalStore(onTheme, () => document.documentElement.className, () => "")

const mixed = new Map<string, string>()
let brush: CanvasRenderingContext2D | null = null

/** A theme token ("--chart-1") or any CSS colour as rgba(), the notation the library reads; tokens here are oklch(). */
export function ink(color: string, alpha = 1): string {
  const value = color.startsWith("--") ? getComputedStyle(document.documentElement).getPropertyValue(color).trim() : color
  const key = `${value}/${alpha}`
  const known = mixed.get(key)
  if (known) return known
  brush ??= Object.assign(document.createElement("canvas"), { width: 1, height: 1 }).getContext("2d", { willReadFrequently: true })!
  brush.clearRect(0, 0, 1, 1)
  brush.fillStyle = value
  brush.fillRect(0, 0, 1, 1)
  const [r, g, b, a] = brush.getImageData(0, 0, 1, 1).data
  const out = `rgba(${r}, ${g}, ${b}, ${((a! / 255) * alpha).toFixed(3)})`
  mixed.set(key, out)
  return out
}

/** The library's time in any of its forms as YYYY-MM-DD. */
export function isoDay(time: Time): string {
  if (typeof time === "string") return time
  if (typeof time === "number") return new Date(time * 1000).toISOString().slice(0, 10)
  return `${time.year}-${String(time.month).padStart(2, "0")}-${String(time.day).padStart(2, "0")}`
}

function tick(time: Time, type: TickMarkType): string {
  const [year, month, day] = isoDay(time).split("-")
  return type === TickMarkType.Year ? year! : type === TickMarkType.Month ? `${Number(month)}월` : `${Number(month)}/${Number(day)}`
}

/** Dragging sideways moves the chart; the wheel and an upward swipe keep scrolling the page. */
export function baseOptions(): DeepPartial<ChartOptions> {
  return {
    autoSize: true,
    layout: {
      background: { type: ColorType.Solid, color: "transparent" }, textColor: ink("--muted-foreground"), fontSize: 11,
      fontFamily: getComputedStyle(document.body).fontFamily, panes: { separatorColor: ink("--border"), separatorHoverColor: ink("--border"), enableResize: false },
    },
    grid: { vertLines: { visible: false }, horzLines: { color: ink("--border", 0.7) } },
    rightPriceScale: { borderVisible: false },
    timeScale: { borderVisible: false, fixLeftEdge: true, fixRightEdge: true, lockVisibleTimeRangeOnResize: true, minBarSpacing: 0.05, tickMarkFormatter: tick },
    crosshair: { mode: CrosshairMode.Magnet, vertLine: { color: ink("--muted-foreground", 0.6), labelBackgroundColor: ink("--muted-foreground") }, horzLine: { visible: false, labelVisible: false } },
    localization: { locale: "ko-KR", timeFormatter: (time: Time) => isoDay(time).replaceAll("-", ".") },
    handleScroll: { mouseWheel: false, pressedMouseMove: true, horzTouchDrag: true, vertTouchDrag: false },
    handleScale: { mouseWheel: false, pinch: true, axisPressedMouseMove: { time: true, price: false }, axisDoubleClickReset: true },
  }
}
