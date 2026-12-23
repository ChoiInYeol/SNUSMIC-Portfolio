import { useSyncExternalStore } from "react"

/** Theme colours for anything drawn on a canvas. */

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
